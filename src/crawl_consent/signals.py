"""Page-level and site-level opt-out signals other than robots.txt.

- TDMRep (W3C Community Group): /.well-known/tdmrep.json, `tdm-reservation`
  HTTP header and `<meta name="tdm-reservation">`.
- Robots directives in `<meta name="robots">` and the `X-Robots-Tag` header,
  including the non-standard `noai` / `noimageai` values.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from html.parser import HTMLParser

from .robots import _pattern_regex


@dataclass
class TdmRule:
    location: str
    reserved: bool
    policy: str | None = None


def parse_tdmrep_json(text: str) -> list[TdmRule]:
    try:
        data = json.loads(text)
    except (ValueError, TypeError):
        return []
    if isinstance(data, dict):
        data = [data]
    rules: list[TdmRule] = []
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or "location" not in item:
            continue
        reserved = str(item.get("tdm-reservation", "0")).strip() == "1"
        rules.append(TdmRule(str(item["location"]), reserved, item.get("tdm-policy")))
    return rules


def tdmrep_for_path(rules: list[TdmRule], path: str) -> TdmRule | None:
    """First rule whose location matches (TDMRep says the first match applies)."""
    for rule in rules:
        loc = rule.location if rule.location.startswith(("/", "*")) else "/" + rule.location
        if _pattern_regex(loc).match(path):
            return rule
    return None


@dataclass
class PageSignals:
    robots: dict[str, set[str]]
    """Directive sets keyed by lower-cased target ('robots' = everyone, or a bot name)."""
    tdm_reserved: bool | None = None
    tdm_policy: str | None = None


class _MetaParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.metas: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "meta":
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        if "name" in a and "content" in a:
            self.metas.append((a["name"].strip().lower(), a["content"]))


def _directives(value: str) -> set[str]:
    return {d.strip().lower() for d in value.split(",") if d.strip()}


def parse_page(html: str | None, headers: dict[str, str] | None) -> PageSignals:
    robots: dict[str, set[str]] = {}
    tdm_reserved: bool | None = None
    tdm_policy: str | None = None

    for name, value in (headers or {}).items():
        lname = name.lower()
        if lname == "x-robots-tag":
            # May be "noai, noindex" or "googlebot: noindex"; several values may be joined by newlines.
            for chunk in value.split("\n"):
                target, _, rest = chunk.partition(":")
                if rest and " " not in target.strip() and target.strip().lower() not in _KNOWN_DIRECTIVES:
                    robots.setdefault(target.strip().lower(), set()).update(_directives(rest))
                else:
                    robots.setdefault("robots", set()).update(_directives(chunk))
        elif lname == "tdm-reservation":
            tdm_reserved = value.strip() == "1"
        elif lname == "tdm-policy":
            tdm_policy = value.strip()

    if html:
        parser = _MetaParser()
        try:
            parser.feed(html)
        except Exception:  # malformed HTML should never break a check
            pass
        for name, content in parser.metas:
            if name == "tdm-reservation":
                tdm_reserved = content.strip() == "1"
            elif name == "tdm-policy":
                tdm_policy = content.strip()
            elif name == "robots" or name.endswith("bot") or name in _BOT_META_NAMES:
                robots.setdefault(name, set()).update(_directives(content))

    return PageSignals(robots=robots, tdm_reserved=tdm_reserved, tdm_policy=tdm_policy)


_KNOWN_DIRECTIVES = {
    "noindex", "nofollow", "none", "noai", "noimageai", "noarchive", "nosnippet",
    "unavailable_after", "max-snippet", "max-image-preview", "max-video-preview",
    "notranslate", "noimageindex", "all", "index", "follow",
}

_BOT_META_NAMES = {"google-extended", "gptbot", "ccbot", "claudebot", "bingbot"}
