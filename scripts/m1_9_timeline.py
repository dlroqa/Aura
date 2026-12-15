#!/usr/bin/env python3
"""M1-9 measurement: the server-side timeline of one streamed turn, from timestamped backend logs.

Reads ``docker compose -p aura-m1a-dev -f docker-compose.dev.yml logs -t --no-color aura`` on stdin
(stdlib only; runs with the macOS system ``python3``). Prints ids, times and outcomes only — the logs
it reads carry no content or credentials (ADR-0012 §5), and nothing else is printed.

Server-side pass conditions (``docs/DEPLOYMENT-M1A-DEV.md`` §4.3), all required for PASS:

  S1  the turn ended ``cancelled lease_expired`` (``--expect unauthorized`` for the revocation run);
  S2  no ``POST …/cancel`` for the turn and no ``ended: complete`` (not a client cancel, not completion);
  S3  end − last accepted lease renewal (or turn start) ≤ LEASE + TICK + 1 s of log tolerance;
  S4  with ``--lock-time``: last accepted renewal ≤ lock + GRACE_CAP, and end ≤ lock + GRACE_CAP +
      LEASE + TICK (the documented bound with a 2 s tolerance on the ≈ 10 s class-key grace);
  S5  with ``--unlock-time``: no sensitive request of the turn's conversation accepted between the end
      and the unlock.

Exit 0 = PASS, 1 = FAIL (a security condition is violated: stop, fail closed), 2 = INCONCLUSIVE (the
turn ended for another reason, e.g. a disconnect → ``cancelled cancelled``, or data is missing).
The on-device half of M1-9 (signatures refused while locked, with the app still running) comes from the
diagnostic build's panel and the owner's observation, not from this script.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone

UTC = timezone.utc  # noqa: UP017 (macOS system python3 is 3.9: no datetime.UTC)

LEASE = 20.0
TICK = 1.0
GRACE_CAP = 12.0  # ≈ 10 s class-key grace (Apple Platform Security; UNVERIFIED on the iPhone) + 2 s
LOG_TOLERANCE = 1.0

_TS = re.compile(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?)(Z|[+-]\d{2}:\d{2})")
_ACCESS = re.compile(r'"(GET|POST|DELETE) (/api/conversations/([0-9a-f]+)[^ "]*) HTTP/[\d.]+" (\d{3})')
_STARTED = re.compile(r"turn ([0-9a-f]+) started \(conversation ([0-9a-f]+), device ([0-9a-f]+)\)")
_ENDED = re.compile(r"turn ([0-9a-f]+) ended: (\w+) ?(\w*)")
_EXPIRED = re.compile(r"turn ([0-9a-f]+): lease expired")
_REVOKED = re.compile(r"turn ([0-9a-f]+): device [0-9a-f]+ revoked")


def parse_time(text: str) -> datetime:
    """RFC 3339 / ISO 8601 with a zone (``Z`` or ``±hh:mm``); nanoseconds are truncated to microseconds."""
    m = _TS.search(text)
    if m is None:
        raise ValueError(f"no timestamp with a time zone in {text!r}")
    stamp, zone = m.groups()
    if "." in stamp:
        head, frac = stamp.split(".")
        stamp = f"{head}.{frac[:6].ljust(6, '0')}"  # Docker trims trailing zeros; 3.9 needs 6 digits
    return datetime.fromisoformat(stamp + ("+00:00" if zone == "Z" else zone)).astimezone(UTC)


@dataclass
class Turn:
    id: str
    conversation: str = ""
    started: datetime | None = None
    ended: datetime | None = None
    outcome: str = ""
    code: str = ""
    expired: datetime | None = None
    revoked: datetime | None = None
    renewals: list[tuple[datetime, int]] = field(default_factory=list)
    cancels: list[datetime] = field(default_factory=list)
    #: (time, method, path, status) of every conversation request seen for the turn's conversation.
    requests: list[tuple[datetime, str, str, int]] = field(default_factory=list)


def parse(lines: list[str]) -> dict[str, Turn]:
    turns: dict[str, Turn] = {}
    by_conversation: list[tuple[datetime, str, str, str, int]] = []
    for line in lines:
        try:
            when = parse_time(line)
        except ValueError:
            continue
        if m := _STARTED.search(line):
            turn = turns.setdefault(m[1], Turn(m[1]))
            turn.conversation, turn.started = m[2], when
        elif m := _EXPIRED.search(line):
            turns.setdefault(m[1], Turn(m[1])).expired = when
        elif m := _REVOKED.search(line):
            turns.setdefault(m[1], Turn(m[1])).revoked = when
        elif m := _ENDED.search(line):
            turn = turns.setdefault(m[1], Turn(m[1]))
            turn.ended, turn.outcome, turn.code = when, m[2], m[3]
        elif m := _ACCESS.search(line):
            by_conversation.append((when, m[1], m[2], m[3], int(m[4])))
    for turn in turns.values():
        for when, method, path, conversation, status in by_conversation:
            if conversation != turn.conversation:
                continue
            turn.requests.append((when, method, path, status))
            if path.endswith(f"/turns/{turn.id}/lease"):
                turn.renewals.append((when, status))
            elif path.endswith(f"/turns/{turn.id}/cancel"):
                turn.cancels.append(when)
    return turns


def _iso(when: datetime | None) -> str:
    return "—" if when is None else when.isoformat(timespec="milliseconds").replace("+00:00", "Z")


def evaluate(
    turn: Turn, expect: str, lock: datetime | None, unlock: datetime | None
) -> tuple[int, list[str]]:
    report: list[str] = []
    fail = inconclusive = False

    def line(status: str, text: str) -> None:
        nonlocal fail, inconclusive
        fail |= status == "FAIL"
        inconclusive |= status == "INCONCLUSIVE"
        report.append(f"{status:<12} {text}")

    report.append(f"INFO         turn {turn.id} (conversation {turn.conversation or '?'})")
    report.append(
        f"INFO         started {_iso(turn.started)}  ended {_iso(turn.ended)}  {turn.outcome} {turn.code}"
    )
    if lock is not None:
        report.append(f"INFO         lock (owner/app)  {_iso(lock)}")
    for when, status in turn.renewals:
        offset = f"  lock{(when - lock).total_seconds():+.1f} s" if lock else ""
        report.append(f"INFO         lease renewal {_iso(when)} → {status}{offset}")

    if turn.started is None or turn.ended is None:
        line("INCONCLUSIVE", "turn start or end not in the log (capture the whole run)")
        return 2, report
    accepted = [when for when, status in turn.renewals if status == 200]
    anchor = max(accepted) if accepted else turn.started

    # S2 first: a client cancel or completion means the server bound was not what ended the turn.
    if turn.outcome == "complete":
        line("INCONCLUSIVE", "S2 the reply completed: it was not interrupted (use the lease-probe profile)")
    elif turn.cancels:
        line("INCONCLUSIVE", f"S2 the client cancelled the turn (POST …/cancel at {_iso(turn.cancels[0])})")
    else:
        line("PASS", "S2 no client cancel, no completion")

    # S1
    if turn.outcome == "cancelled" and turn.code == expect:
        line("PASS", f"S1 ended by the server: cancelled {expect}")
    elif turn.outcome == "cancelled" and turn.code == "cancelled":
        line("INCONCLUSIVE", "S1 ended 'cancelled cancelled': the connection closed (disconnect) — repeat")
    else:
        line("INCONCLUSIVE", f"S1 ended '{turn.outcome} {turn.code}', expected 'cancelled {expect}'")

    # S3 (lease runs only): the server's own bound after the last signature it accepted.
    if expect == "lease_expired":
        gap = (turn.ended - anchor).total_seconds()
        limit = LEASE + TICK + LOG_TOLERANCE
        what = "last accepted renewal" if accepted else "turn start (no accepted renewal)"
        line("PASS" if gap <= limit else "FAIL", f"S3 end − {what} = {gap:.1f} s (limit {limit:.0f} s)")

    # S4: the documented bound from the moment of locking.
    if lock is not None and expect == "lease_expired":
        late = [when for when in accepted if (when - lock).total_seconds() > GRACE_CAP]
        if late:
            first = (late[0] - lock).total_seconds()
            line("FAIL", f"S4 a renewal was accepted {first:.1f} s after locking (cap {GRACE_CAP:.0f} s)")
        else:
            line("PASS", f"S4 no renewal accepted later than lock + {GRACE_CAP:.0f} s")
        total = (turn.ended - lock).total_seconds()
        bound = GRACE_CAP + LEASE + TICK
        line("PASS" if total <= bound else "FAIL", f"S4 end − lock = {total:.1f} s (bound {bound:.0f} s)")
    elif expect == "lease_expired":
        line("INCONCLUSIVE", "S4 not evaluated: pass --lock-time from the diagnostic panel")

    # S5: nothing sensitive accepted for that conversation after the end while still locked.
    if unlock is not None:
        after = [r for r in turn.requests if turn.ended < r[0] < unlock and r[3] < 400]
        if after:
            when, method, path, status = after[0]
            line("FAIL", f"S5 {method} {path} → {status} at {_iso(when)}, before the unlock")
        else:
            line("PASS", "S5 no conversation request accepted between the end and the unlock")

    code = 1 if fail else 2 if inconclusive else 0
    report.append(
        {0: "SERVER-SIDE RESULT: PASS", 1: "SERVER-SIDE RESULT: FAIL", 2: "SERVER-SIDE RESULT: INCONCLUSIVE"}[
            code
        ]
    )
    return code, report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--turn", help="turn id (default: the last turn that ended in the log)")
    parser.add_argument("--expect", choices=("lease_expired", "unauthorized"), default="lease_expired")
    parser.add_argument("--lock-time", help="ISO time with zone, e.g. 2026-12-16T10:00:00.250Z")
    parser.add_argument("--unlock-time", help="ISO time with zone")
    args = parser.parse_args(argv)
    turns = parse(sys.stdin.read().splitlines())
    ended = sorted(
        (t for t in turns.values() if t.ended), key=lambda t: t.ended.timestamp() if t.ended else 0.0
    )
    turn = turns.get(args.turn) if args.turn else (ended[-1] if ended else None)
    if turn is None:
        print("INCONCLUSIVE no matching turn in the log")
        return 2
    lock = parse_time(args.lock_time) if args.lock_time else None
    unlock = parse_time(args.unlock_time) if args.unlock_time else None
    code, report = evaluate(turn, args.expect, lock, unlock)
    print("\n".join(report))
    return code


if __name__ == "__main__":
    sys.exit(main())
