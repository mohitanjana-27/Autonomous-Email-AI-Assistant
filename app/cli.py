"""Owner-operated OAuth and read-only synthetic mailbox commands."""

import argparse
import asyncio
import json
import sys
import unicodedata

from app.accounts import (
    AccountError, connect, connected_credentials, disconnect, confirm_external_revocation,
)
from app.audit import AuditError, audit_operation, recent_audit
from app.config import ConfigurationError, load_settings
from app.gmail.client import demo_messages


def safe_excerpt(value: object, limit: int = 300) -> str:
    text = str(value or "")[:limit]
    return "".join(" " if unicodedata.category(c).startswith("C") else c for c in text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("connect", "status", "read", "disconnect", "audit"))
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--show-excerpts", action="store_true",
                        help="Explicitly display bounded synthetic message excerpts.")
    parser.add_argument("--refresh", action="store_true",
                        help="Force a token refresh with the status command.")
    parser.add_argument("--confirm-revoked", action="store_true",
                        help="Confirm manual revocation in Google Account and clear a pending disconnect.")
    args = parser.parse_args()
    if args.refresh and args.command != "status":
        parser.error("--refresh is only valid with status")
    if args.confirm_revoked and args.command != "disconnect":
        parser.error("--confirm-revoked is only valid with disconnect")
    try:
        settings = load_settings()
        if args.command == "connect":
            connect(settings)
            print("Connected: verified configured test account and Gmail read-only scope.")
        elif args.command == "status":
            connected_credentials(settings, force_refresh=args.refresh)
            print("Connected: verified configured test account."
                  + (" Token refreshed." if args.refresh else ""))
        elif args.command == "disconnect":
            if args.confirm_revoked:
                confirm_external_revocation(settings)
                print("Disconnected: owner confirmed external revocation; local token removed.")
            else:
                disconnect(settings)
                print("Disconnected: grant revoked and local token removed.")
        elif args.command == "audit":
            for record in recent_audit(settings):
                print(json.dumps(record))
        else:
            with audit_operation(settings, "read"):
                messages = asyncio.run(demo_messages(settings, args.limit))
            print(f"Read {len(messages)} eligible test message(s) in bounded scan.")
            if args.show_excerpts:
                for msg in messages:
                    print(f"ID: {safe_excerpt(msg.get('id'))}")
                    print(f"Subject: {safe_excerpt(msg.get('subject'))}")
                    print(f"Excerpt: {safe_excerpt(msg.get('plaintextBody'))}")
        return 0
    except (ConfigurationError, AccountError, AuditError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Operation failed. Check local credential storage and configuration.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
