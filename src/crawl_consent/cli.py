from __future__ import annotations

import argparse
import json
import sys

from .core import Checker
from .purposes import Purpose


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="crawl-consent", description=__doc__ or "Check AI crawling consent for URLs.")
    p.add_argument("urls", nargs="+", help="URLs to check")
    p.add_argument("-p", "--purpose", choices=[x.value for x in Purpose], action="append",
                   help="purpose to check (repeatable; default: all three)")
    p.add_argument("-a", "--agent", help="check only this user-agent token instead of the purpose's default list")
    p.add_argument("--no-page", action="store_true", help="skip fetching the page itself (site files only)")
    p.add_argument("--json", action="store_true", help="print JSON lines")
    args = p.parse_args(argv)

    checker = Checker(check_page=not args.no_page)
    purposes = args.purpose or [x.value for x in Purpose]
    any_denied = False
    for url in args.urls:
        for purpose in purposes:
            d = checker.check(url, purpose, args.agent)
            any_denied |= not d.allowed
            if args.json:
                print(json.dumps(d.to_dict(), ensure_ascii=False))
                continue
            mark = "ALLOW" if d.allowed else "DENY "
            print(f"{mark}  {purpose:<6}  {url}")
            for s in d.signals:
                print(f"         {s.verdict:<5}  {s.source:<14}  {s.detail}")
    return 1 if any_denied else 0


if __name__ == "__main__":
    sys.exit(main())
