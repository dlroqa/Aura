"""Check the A-6 backend log before it is uploaded as a CI artifact; withhold it on any doubt.

The A-6 end-to-end test runs a loopback Aura server whose log holds ids, routes, status codes and
outcomes only (``aura_server.__main__.configure_aura_logging``; uvicorn access lines with query strings
redacted by ``aura_server.auth.RedactQueryFilter``). This script does not trust that design: it looks
for sensitive material and uploads the log only if none is found.

    python3 -I scripts/ci_server_log_check.py --self-test
    python3 -I scripts/ci_server_log_check.py --log SRC --output DST --summary SUM \\
        [--secret-file T --secret-file C] [--require-secrets] [--marker TEXT ...]

Exit status: 0 = no sensitive pattern found, DST holds exactly the bytes that were checked; 2 = the
log is withheld (a detector matched, the log is not in the expected format, or a credential file needed
for the check is missing); 1 = the check could not complete. On 1 and 2 DST does not exist. Temporary
files are written only in --staging (default: the directory of SRC), which must lie outside the
directories of DST and SUM, and are renamed into place: an interrupted write can never leave a partial
or unchecked copy in an uploaded directory. SUM holds
counts and fixed labels only (never log content), on 0 and 2. Nothing from the log, the credential files
or an exception message is ever printed.

Detection is pattern-based: it finds the listed classes of material, it does not prove that a log is
free of every sensitive value. Standard library only; Python 3.9+ (the runner's ``python3``).
"""

from __future__ import annotations

import argparse
import ipaddress
import os
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

MIN_PREFIX = 12  # as scripts/ci_redact_credentials.py: XCTest prints typed text truncated to a prefix
MAX_BYTES = 8 * 1024 * 1024
#: Synthetic conversation text of the A-6 UI test (typed messages) and of the fake provider (reply).
DEFAULT_MARKERS = (
    "Synthetic check one",
    "Synthetic check two",
    "synthetic reply from the fake provider",
    "(context: ",
)

_TS = r"(?:\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z )?"
LEVEL_LINE = re.compile(r"^" + _TS + r"(DEBUG|INFO|WARNING|ERROR|CRITICAL):\s+(.*)$")
ACCESS = re.compile(r'^\S+:\d+ - "([A-Z]+) (\S+) HTTP/[0-9.]+" (\d{3})(?: .*)?$')
TURN_STARTED = re.compile(r"\bturn [0-9a-f]+ started \(")
TURN_ENDED = re.compile(r"\bturn [0-9a-f]+ ended: (\w+) ?(\w*)\s*$")
LEASE_EXPIRED = re.compile(r"\bturn [0-9a-f]+: lease expired$")
REVOKED = re.compile(r"\bturn [0-9a-f]+: device [0-9a-f]+ revoked, stopping$")

METHODS = {"GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"}
ROUTES = (
    "/api/health",
    "/api/session",
    "/api/providers",
    "/api/device/keys",
    "/api/auth/challenge",
    "/api/conversations",
    "/api/conversations/{id}",
    "/api/conversations/{id}/turns",
    "/api/conversations/{id}/turns/{id}/lease",
    "/api/conversations/{id}/turns/{id}/cancel",
    "/api/conversations/{id}/turns/{id}/tool-results/{id}",
)
TURN_STATUSES = {"complete", "partial", "failed", "cancelled"}
#: aura_server.errors.ErrorCode values (kept equal by tests/unit/test_ci_server_log_check.py) and
#: provider finish reasons; anything else is counted as "other".
TURN_DETAILS = {
    "unauthorized", "locked", "proof_required", "proof_invalid", "proof_stale", "enrollment_required",
    "enrollment_invalid", "already_enrolled", "presence_required", "forbidden_client", "not_found",
    "invalid_request", "turn_in_progress", "rate_limited", "lease_expired", "cancelled", "tool_rejected",
    "tool_timeout", "confirmation_declined", "storage_full", "storage_unavailable", "provider_unavailable",
    "provider_timeout", "provider_auth", "provider_misconfigured", "stream_interrupted", "turn_deadline",
    "turn_ended",
    "stop", "length", "tool_calls", "content_filter",
}  # fmt: skip

#: Category → patterns. Categories are the only detection detail that is ever reported.
DETECTORS: dict[str, tuple[re.Pattern[str], ...]] = {
    "authorization_header": (
        re.compile(r"(?i)\bauthorization\b\s*[:=]"),
        re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{8,}"),
    ),
    "proof_or_signature": (
        re.compile(r"(?i)\baura-proof(?:-epoch)?\b\s*[:=]"),
        re.compile(r"\bv1;[^;\s]+;[^;\s]*;\d+;[^;\s]+;[^;\s]*;[A-Za-z0-9_-]{16,}"),
        re.compile(r"(?i)\bsignature\b\s*[:=]\s*[A-Za-z0-9+/_-]{16,}"),
    ),
    "pem_block": (re.compile(r"-----BEGIN [A-Z0-9 ]+-----"),),
    "api_key_or_password": (
        re.compile(r"(?i)\b(?:api[_-]?key|secret|passw(?:or)?d|private[_-]?key)\b\s*[:=]\s*\S"),
        re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\."),
    ),
    # Shapes of the pairing token (secrets.token_urlsafe(32): 43 base64url characters) and of the
    # enrollment code (device_auth.format_code: base32 in dashed groups of 4), even without the values.
    "token_shape": (
        re.compile(
            r"(?<![A-Za-z0-9_-])(?=[A-Za-z0-9_-]*[A-Z])(?=[A-Za-z0-9_-]*[a-z])(?=[A-Za-z0-9_-]*\d)"
            r"[A-Za-z0-9_-]{43}(?![A-Za-z0-9_-])"
        ),
    ),
    "enrollment_code_shape": (
        re.compile(r"(?<![A-Za-z0-9])[A-Z2-7]{4}(?:-[A-Z2-7]{1,4}){3,}(?![A-Za-z0-9])"),
    ),
    "unredacted_query": (re.compile(r'"[A-Z]+ [^"\s?]*\?(?!\[redacted\] )[^"\s]*'),),
    "private_hostname": (
        re.compile(r"(?i)\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:local|lan|internal|home\.arpa)\b(?![.\w])"),
    ),
}
PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(n)
    for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10")
) + tuple(ipaddress.ip_network(n) for n in ("fc00::/7", "fe80::/10"))
IPV4 = re.compile(r"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])")
IPV6 = re.compile(r"(?<![0-9A-Za-z:])([0-9A-Fa-f]{0,4}(?::[0-9A-Fa-f]{0,4}){2,7})(?![0-9A-Za-z:])")
CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


class Withheld(Exception):
    """The log must not be uploaded; ``reason`` is a fixed label."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def needles(values: list[str]) -> list[str]:
    """Every value's 12-character prefix, also in the code's normalized form (upper case, no dashes).
    A longer prefix or the full value contains it, so one needle per form is enough."""
    found = set()
    for value in values:
        for form in (value, "".join(ch for ch in value.upper() if ch.isalnum())):
            if len(form) >= MIN_PREFIX:
                found.add(form[:MIN_PREFIX])
    return sorted(found)


def private_addresses(text: str) -> int:
    hits = 0
    for regex in (IPV4, IPV6):
        for match in regex.finditer(text):
            try:
                address = ipaddress.ip_address(match.group(1))
            except ValueError:
                continue
            if any(address in net for net in PRIVATE_NETWORKS if net.version == address.version):
                hits += 1
    return hits


def detect(text: str, values: list[str], markers: list[str]) -> Counter[str]:
    """Number of hits per category; only the category names and counts leave this function."""
    found: Counter[str] = Counter()
    lowered = text.lower()
    for needle in needles(values):
        found["credential_value"] += lowered.count(needle.lower())
    for marker in markers:
        found["conversation_content"] += lowered.count(marker.lower())
    for category, patterns in DETECTORS.items():
        for pattern in patterns:
            found[category] += len(pattern.findall(text))
    found["private_address"] += private_addresses(text)
    return +found  # drop zero counts


def route_of(path: str) -> str:
    template = re.sub(r"/[0-9a-f]{8,}(?=/|$)", "/{id}", path)
    template = re.sub(r"(/tool-results)/[^/]+$", r"\1/{id}", template)
    return template if template in ROUTES else "other"


def diagnostics(text: str) -> Counter[str]:
    """Counts with fixed labels: request lines by method/route/status, levels, turn outcomes."""
    counts: Counter[str] = Counter()
    for line in text.splitlines():
        counts["lines"] += 1
        if line.startswith("Traceback (most recent call last)"):
            counts["tracebacks"] += 1
        m = LEVEL_LINE.match(line)
        if m is None:
            counts["lines_unrecognized"] += 1
            continue
        counts["level_" + m.group(1).lower()] += 1
        message = m.group(2)
        access = ACCESS.match(message)
        if access is not None:
            method = access.group(1) if access.group(1) in METHODS else "OTHER"
            counts[f"request {method} {route_of(access.group(2).split('?', 1)[0])} {access.group(3)}"] += 1
        elif (ended := TURN_ENDED.search(message)) is not None:
            status = ended.group(1) if ended.group(1) in TURN_STATUSES else "other"
            detail = (
                ended.group(2)
                if ended.group(2) in TURN_DETAILS
                else ("none" if not ended.group(2) else "other")
            )
            counts[f"turn_ended {status} {detail}"] += 1
        elif TURN_STARTED.search(message):
            counts["turn_started"] += 1
        elif LEASE_EXPIRED.search(message):
            counts["turn_lease_expired"] += 1
        elif REVOKED.search(message):
            counts["turn_device_revoked"] += 1
        elif message.startswith("aura_server.auth allowed "):
            counts["auth_allowed"] += 1
        elif message.startswith("aura_server.auth denied "):
            counts["auth_denied"] += 1
        elif message.startswith("aura_server.auth rejected "):
            counts["auth_rejected"] += 1
    return counts


def check(data: bytes, values: list[str], markers: list[str]) -> tuple[Counter[str], Counter[str]]:
    """Returns (detections, diagnostics). Raises ``Withheld`` for a log in an unexpected format."""
    if not data:
        raise Withheld("empty_log")
    if len(data) > MAX_BYTES:
        raise Withheld("unexpected_format_size")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise Withheld("unexpected_format_not_utf8") from None
    if CONTROL.search(text):
        raise Withheld("unexpected_format_control_characters")
    counts = diagnostics(text)
    if sum(n for key, n in counts.items() if key.startswith("level_")) == 0:
        raise Withheld("unexpected_format_no_log_lines")
    return detect(text, values, markers), counts


def outside(staging: Path, destinations: list[Path]) -> bool:
    """True if ``staging`` is neither a destination's directory nor inside one (uploaded directories)."""
    root = staging.resolve()
    return all(root != d.parent.resolve() and d.parent.resolve() not in root.parents for d in destinations)


def write_atomically(path: Path, data: bytes, staging: Path) -> None:
    """Writes into ``staging`` (a directory that is never uploaded) and renames into place, so a partial
    or interrupted copy can only ever be left in ``staging``, never next to ``path``."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=staging, prefix=".check-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def summary_text(name: str, reasons: list[str], counts: Counter[str], size: int) -> str:
    lines = [
        f"{name}: {'withheld' if reasons else 'uploaded'}",
        f"withheld_reasons: {','.join(sorted(reasons)) or 'none'}",
        f"bytes: {size}",
    ]
    lines += [f"{key}: {counts[key]}" for key in sorted(counts)]
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> int:
    output: Path = args.output
    summary: Path = args.summary
    output.unlink(missing_ok=True)
    summary.unlink(missing_ok=True)
    name = output.name
    staging: Path = args.staging or args.log.parent
    if not staging.is_dir() or not outside(staging, [output, summary]):
        raise ValueError("staging directory must exist outside the output directories")
    values = [f.read_text().strip() for f in args.secret_file if f.is_file()]
    reasons: list[str] = []
    counts: Counter[str] = Counter()
    size = 0
    if args.require_secrets and (
        len(values) != len(args.secret_file) or any(len(v) < MIN_PREFIX for v in values)
    ):
        reasons.append("credential_files_missing")
    if not args.log.is_file():
        reasons.append("log_missing")
    else:
        data = args.log.read_bytes()
        size = len(data)
        try:
            detections, counts = check(data, values, [*DEFAULT_MARKERS, *args.marker])
        except Withheld as withheld:
            reasons.append(withheld.reason)
        else:
            counts.update({f"detected_{k}": v for k, v in detections.items()})
            reasons += sorted(detections)
            if not reasons:
                write_atomically(output, data, staging)  # exactly the bytes that were checked
    write_atomically(summary, summary_text(name, reasons, counts, size).encode(), staging)
    print(summary_text(name, reasons, counts, size), end="")
    return 2 if reasons else 0


def self_test() -> bool:
    """Synthetic canaries: a log shaped like a real A-6 server log passes; each class is detected."""
    token = "Canary" + "Bq7" * 12 + "-"  # 43 characters, base64url
    code = "ABCD-EFGH-IJKL-MNOP-QRST-UVWX-YZ"  # 32 characters, dashed base32 shape
    safe = (
        "INFO:     Started server process [4242]\n"
        'INFO:     127.0.0.1:50000 - "GET /api/health HTTP/1.1" 200 OK\n'
        "INFO:     aura_server.turns turn 0123456789abcdef0123456789abcdef started "
        "(conversation 89abcdef0123456789abcdef01234567, device 0a1b2c3d)\n"
        'INFO:     127.0.0.1:50001 - "POST /api/conversations/'
        '89abcdef0123456789abcdef01234567/turns HTTP/1.1" 200 OK\n'
        "INFO:     aura_server.turns turn 0123456789abcdef0123456789abcdef ended: complete stop\n"
    )
    cases = {
        "credential_value": f"INFO:     x {token[:14]}...\n",
        "conversation_content": "INFO:     synthetic check ONE\n",
        "authorization_header": "INFO:     Authorization: Bearer abcdefghij\n",
        "proof_or_signature": "INFO:     Aura-Proof: v1;k;e;1;n;;" + "A" * 20 + "\n",
        "pem_block": "-----BEGIN " + "PRIVATE KEY-----\nINFO:     x\n",
        "api_key_or_password": "INFO:     api_key=x\n",
        "token_shape": f"INFO:     {'Zz9' * 14}A\n",
        "enrollment_code_shape": "INFO:     WXYZ-2345-6723-4567-ABCD\n",
        "unredacted_query": 'INFO:     127.0.0.1:1 - "GET /api/session?token=x HTTP/1.1" 401 Unauthorized\n',
        "private_address": "INFO:     192.168.1.20:5000 and fd00::1\n",
        "private_hostname": "INFO:     runner-mac.local\n",
    }
    detections, counts = check(safe.encode(), [token, code], list(DEFAULT_MARKERS))
    ok = not detections and counts["turn_ended complete stop"] == 1
    for category, extra in cases.items():
        found, _ = check((safe + extra).encode(), [token, code], list(DEFAULT_MARKERS))
        ok = ok and category in found
    try:
        check(b"\xff\xfe" + safe.encode(), [], [])
        ok = False
    except Withheld:
        pass
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--log", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--secret-file", action="append", default=[], type=Path)
    parser.add_argument("--require-secrets", action="store_true")
    parser.add_argument("--marker", action="append", default=[])
    parser.add_argument(
        "--staging", type=Path, help="temporary-file directory, never uploaded (default: --log's)"
    )
    args = parser.parse_args(argv)
    if args.self_test:
        ok = self_test()
        print("server log check self-test (synthetic canaries): " + ("passed" if ok else "FAILED"))
        return 0 if ok else 1
    if args.log is None or args.output is None or args.summary is None:
        print("::error::--log, --output and --summary are required")
        return 1
    try:
        return run(args)
    except Exception as exc:  # fail closed; only the exception type is printed, never its message
        for path in (args.output, args.summary):
            path.unlink(missing_ok=True)
        print(f"::error::server log check did not complete ({type(exc).__name__}); log withheld")
        return 1


if __name__ == "__main__":
    sys.exit(main())
