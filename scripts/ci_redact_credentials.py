"""Remove the throwaway A-6 CI credentials from files before they are uploaded as artifacts.

The A-6 end-to-end test types a CI-only pairing token and enrollment code (issued by a loopback
server that ends with the runner). XCTest records typed text in its logs and activities, truncated
to a prefix, so every prefix of 12 or more characters is treated as credential material.

    python3 -I scripts/ci_redact_credentials.py --self-test
    python3 -I scripts/ci_redact_credentials.py --secret-file T --secret-file C \\
        --strict DIR [DIR ...] [--images-ok DIR ...] [--require-secrets]

``--strict`` directories keep only text files (redacted); anything else (screenshots, compressed or
binary exports) is deleted, because it cannot be checked. ``--images-ok`` directories also keep
PNG/JPEG screenshots (the intentional, post-pairing screenshots). After redaction every remaining
file is checked again; a file that still holds credential material is deleted and the exit status is
1. Credential values are never printed. Standard library only; Python 3.9+ (runner ``python3``).
"""

from __future__ import annotations

import argparse
import secrets
import string
import sys
import tempfile
from pathlib import Path

MIN_PREFIX = 12
MARK = b"<redacted>"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}


def needles(values: list[str]) -> list[bytes]:
    """Full values and every prefix of at least ``MIN_PREFIX`` characters, longest first."""
    found = {v[:n] for v in values if len(v) >= MIN_PREFIX for n in range(MIN_PREFIX, len(v) + 1)}
    return [n.encode() for n in sorted(found, key=len, reverse=True)]


def is_text(data: bytes) -> bool:
    if b"\x00" in data:
        return False
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def holds(data: bytes, values: list[str]) -> bool:
    return any(v[:MIN_PREFIX].encode() in data for v in values if len(v) >= MIN_PREFIX)


def sanitize(values: list[str], strict: list[Path], images_ok: list[Path]) -> tuple[int, int]:
    """Redacts in place. Returns (files withheld because they are not plain text, files withheld
    because credential material remained after redaction); withheld files are deleted."""
    patterns = needles(values)
    unchecked = failed = 0
    roots = [(root, False) for root in strict] + [(root, True) for root in images_ok]
    for root, keep_images in roots:
        if not root.is_dir():
            continue
        for path in sorted(p for p in root.rglob("*") if p.is_file()):
            data = path.read_bytes()
            if not is_text(data):
                if keep_images and path.suffix.lower() in IMAGE_SUFFIXES:
                    continue
                path.unlink()
                print(f"withheld (not plain text, cannot be checked): {path}")
                unchecked += 1
                continue
            cleaned = data
            for pattern in patterns:
                cleaned = cleaned.replace(pattern, MARK)
            if cleaned != data:
                path.write_bytes(cleaned)
                print(f"redacted: {path}")
            if holds(cleaned, values):
                path.unlink()
                print(f"::error::credential material remained; withheld: {path}")
                failed += 1
    return unchecked, failed


def self_test() -> bool:
    """Synthetic canaries shaped like the real values (43-character base64url token, dashed base32
    enrollment code) and like XCTest's truncated "Type '...'" lines seen in historical e2e.log files."""
    alphabet = string.ascii_letters + string.digits + "-_"
    token = "".join(secrets.choice(alphabet) for _ in range(43))
    code = "-".join(
        "".join(secrets.choice(string.ascii_uppercase + "234567") for _ in range(4)) for _ in range(8)
    )
    values = [token, code]
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        strict, shots = base / "strict", base / "shots"
        (strict / "nested").mkdir(parents=True)
        shots.mkdir()
        (strict / "e2e.log").write_text(
            f"    t =    41.94s Type '{token[:18]}...' into \"Pairing token\" TextField\n"
            f"    t =    53.71s Type '{code[:18]}...' into SecureTextField (First Match)\n"
            f"full {token} and {code}\n"
            "    t =    62.88s Type 'Synthetic check one' into \"Message Aura\" TextView\n"
        )
        (strict / "nested" / "activities.json").write_text(f'{{"title": "Type \'{code[:12]}...\'"}}')
        (strict / "clean.txt").write_text("nothing secret\n")
        (strict / "export.gz").write_bytes(b"\x1f\x8b\x08\x00" + token.encode())
        (strict / "failure.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00" + code.encode())
        (shots / "launch-light.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00pixels")
        (shots / "debug.txt").write_text(f"value: {token[:15]}...\n")
        unchecked, failed = sanitize(values, [strict], [shots])
        log = (strict / "e2e.log").read_text()
        checks = [
            unchecked == 2,  # the compressed export and the strict-directory screenshot
            failed == 0,
            not (strict / "export.gz").exists(),
            not (strict / "failure.png").exists(),
            (shots / "launch-light.png").exists(),
            "Synthetic check one" in log,
            log.count("<redacted>") == 4,
            (strict / "clean.txt").read_text() == "nothing secret\n",
        ]
        checks.append(not residue(values, [strict, shots]))
    return all(checks)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--secret-file", action="append", default=[], type=Path)
    parser.add_argument("--require-secrets", action="store_true")
    parser.add_argument("--strict", nargs="*", default=[], type=Path)
    parser.add_argument("--images-ok", nargs="*", default=[], type=Path)
    args = parser.parse_args(argv)
    if args.self_test:
        ok = self_test()
        print("redaction self-test (synthetic canaries): " + ("passed" if ok else "FAILED"))
        return 0 if ok else 1
    values = [f.read_text().strip() for f in args.secret_file if f.is_file()]
    print(f"credential values loaded: {len(values)} of {len(args.secret_file)}")
    if args.require_secrets and len(values) != len(args.secret_file):
        print("::error::expected credential files are missing; nothing can be verified as sanitized")
        return 1
    unchecked, failed = sanitize(values, args.strict, args.images_ok)
    # Non-text files deleted from --strict directories are expected (they are never uploaded);
    # credential material that survived redaction fails the step (those files are deleted too).
    print(f"files withheld: {unchecked} not plain text, {failed} with remaining credential material")
    return 1 if failed or residue(values, args.strict + args.images_ok) else 0


def residue(values: list[str], roots: list[Path]) -> bool:
    """Final check over everything left for upload (screenshots in --images-ok directories excepted)."""
    for root in roots:
        if not root.is_dir():
            continue
        for path in root.rglob("*"):
            if not path.is_file() or path.suffix.lower() in IMAGE_SUFFIXES:
                continue
            if holds(path.read_bytes(), values):
                return True
    return False


if __name__ == "__main__":
    sys.exit(main())
