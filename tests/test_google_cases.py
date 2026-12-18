"""Cases taken from Google's robots.txt parser tests (Apache 2.0):
https://github.com/google/robotstxt/blob/master/robots_test.cc

tests/google/cases.json holds every EXPECT that uses plain string literals.
Tests named GoogleOnly_* cover Google's own extensions, not RFC 9309.
Known differences are listed in KNOWN_DIFF with the reason.
"""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from crawl_consent import robots

CASES = json.loads((Path(__file__).parent / "google" / "cases.json").read_text(encoding="utf-8"))


def path_of(url: str) -> str:
    p = urlsplit(url)
    path = p.path or "/"
    return path + (f"?{p.query}" if p.query else "")


def verdict(c) -> bool:
    if not c["agent"] or not c["robots"].strip():
        return True
    return robots.parse(c["robots"]).is_allowed(c["agent"], path_of(c["url"]))[0]


def case_id(c):
    return f'{c["test"]}:{c["agent"]}:{c["url"][:40]}'


KNOWN_DIFF: dict[str, str] = {
    "GoogleOnly_IndexHTMLisDirectory:foobot:http://foo.com/allowed-slash/":
        "Google-only: treats /dir/index.html as /dir/. Not in RFC 9309.",
}

@pytest.mark.parametrize("c", CASES, ids=[case_id(c) for c in CASES])
def test_google_case(c):
    if case_id(c) in KNOWN_DIFF:
        pytest.xfail(KNOWN_DIFF[case_id(c)])
    assert verdict(c) == c["allowed"]
