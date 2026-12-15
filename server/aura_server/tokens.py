"""Device token administration (ADR-0007, ADR-0014), run on the server host only.

    python -m aura_server.tokens issue "Owner iPhone"            # prints the token ONCE
    python -m aura_server.tokens issue "Laptop browser" --browser  # general routes only (ADR-0014 §7)
    python -m aura_server.tokens enroll <id>                       # prints a single-use enrollment code ONCE
    python -m aura_server.tokens list
    python -m aura_server.tokens revoke <id>                       # deletes the token and its proof keys

Uses ``AURA_TOKENS_FILE``. Only SHA-256 digests of tokens and codes are written to disk (mode 0600).
"""

from __future__ import annotations

import argparse
import sys

from .auth import TokenStore
from .config import Settings
from .device_auth import CODE_TTL_SECONDS, ClientClass, DeviceAuthStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aura_server.tokens")
    sub = parser.add_subparsers(dest="command", required=True)
    issue = sub.add_parser("issue", help="create a device token and print it once")
    issue.add_argument("name", help="device label, e.g. 'Owner iPhone' (no secrets)")
    issue.add_argument("--browser", action="store_true", help="browser token: general routes only")
    enroll = sub.add_parser("enroll", help="print a single-use proof-key enrollment code (valid 10 minutes)")
    enroll.add_argument("id")
    sub.add_parser("list", help="list devices (never prints tokens)")
    revoke = sub.add_parser("revoke", help="revoke a device token and delete its enrolled keys")
    revoke.add_argument("id")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if settings.tokens_file is None:
        print("AURA_TOKENS_FILE is not set.", file=sys.stderr)
        return 2
    store = TokenStore(settings.tokens_file)
    device_auth = DeviceAuthStore(settings.device_auth_file)

    if args.command == "issue":
        device, token = store.issue(args.name)
        if args.browser:
            device_auth.set_client_class(device.id, ClientClass.BROWSER)
        print(f"Device id: {device.id}  name: {device.name}")
        print("Token (shown once; enter it in the Aura app, then clear this terminal):")
        print(token)
        return 0
    if args.command == "enroll":
        if not store.exists(args.id):
            print(f"No device with id {args.id}", file=sys.stderr)
            return 1
        try:
            code = device_auth.issue_code(args.id)
        except ValueError as exc:
            print(f"Refused: {exc}", file=sys.stderr)
            return 1
        print(f"Enrollment code for {args.id} (single use, valid {CODE_TTL_SECONDS // 60} minutes;")
        print("enter it in the Aura iPhone app's native prompt, then clear this terminal):")
        print(code)
        return 0
    if args.command == "list":
        for d in store.devices():
            info = device_auth.summary(d.id)
            key = info["unlock_key_id"] or "-"
            enrolled = info["enrolled_at"] or ("code pending" if info["code_pending"] else "not enrolled")
            print(f"{d.id}  {d.created}  {info['client']:<7}  key {key}  {enrolled}  {d.name}")
        return 0
    if store.revoke(args.id, device_auth):
        print(f"Revoked {args.id} (token and enrolled keys deleted)")
        return 0
    print(f"No device with id {args.id}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
