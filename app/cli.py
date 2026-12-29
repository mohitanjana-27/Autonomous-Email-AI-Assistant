"""Owner-operated OAuth and read-only synthetic mailbox commands."""

import argparse
import asyncio
import sys
import unicodedata

from app.accounts import AccountError, connect, connected_credentials, disconnect
from app.config import ConfigurationError, load_settings
from app.gmail.client import demo_messages


def safe_excerpt(value: object, limit: int = 300) -> str:
    text = str(value or "")[:limit]
    return "".join(" " if unicodedata.category(c).startswith("C") else c for c in text)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("connect", "status", "read", "disconnect"))
    parser.add_argument("--limit", type=int, choices=range(1, 6), default=5)
    parser.add_argument("--show-excerpts", action="store_true",
                        help="Explicitly display bounded synthetic message excerpts.")
    args = parser.parse_args()
    try:
        settings = load_settings()
        if args.command == "connect":
            connect(settings)
            print("Connected: verified configured test account and Gmail read-only scope.")
        elif args.command == "status":
            connected_credentials(settings)
            print("Connected: verified configured test account.")
        elif args.command == "disconnect":
            disconnect(settings)
            print("Disconnected: grant revoked and local token removed.")
        else:
            messages = asyncio.run(demo_messages(settings, args.limit))
            print(f"Read {len(messages)} eligible test message(s) in bounded scan.")
            if args.show_excerpts:
                for msg in messages:
                    print(f"ID: {safe_excerpt(msg.get('id'))}")
                    print(f"Subject: {safe_excerpt(msg.get('subject'))}")
                    print(f"Excerpt: {safe_excerpt(msg.get('plaintextBody'))}")
        return 0
    except (ConfigurationError, AccountError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("Operation failed. Check local credential storage and configuration.", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
