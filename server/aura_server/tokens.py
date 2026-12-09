"""Device token administration (ADR-0007), run on the server host only.

    python -m aura_server.tokens issue "Owner iPhone"   # prints the token ONCE
    python -m aura_server.tokens list
    python -m aura_server.tokens revoke <id>

Uses ``AURA_TOKENS_FILE``. Only SHA-256 digests are written to disk (mode 0600).
"""

from __future__ import annotations

import argparse
import sys

from .auth import TokenStore
from .config import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m aura_server.tokens")
    sub = parser.add_subparsers(dest="command", required=True)
    issue = sub.add_parser("issue", help="create a device token and print it once")
    issue.add_argument("name", help="device label, e.g. 'Owner iPhone' (no secrets)")
    sub.add_parser("list", help="list devices (never prints tokens)")
    revoke = sub.add_parser("revoke", help="revoke a device token by id")
    revoke.add_argument("id")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    if settings.tokens_file is None:
        print("AURA_TOKENS_FILE is not set.", file=sys.stderr)
        return 2
    store = TokenStore(settings.tokens_file)

    if args.command == "issue":
        device, token = store.issue(args.name)
        print(f"Device id: {device.id}  name: {device.name}")
        print("Token (shown once; enter it in the Aura app, then clear this terminal):")
        print(token)
        return 0
    if args.command == "list":
        for d in store.devices():
            print(f"{d.id}  {d.created}  {d.name}")
        return 0
    if store.revoke(args.id):
        print(f"Revoked {args.id}")
        return 0
    print(f"No device with id {args.id}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
