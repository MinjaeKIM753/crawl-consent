from __future__ import annotations

import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Literal
from urllib.parse import urlsplit

from . import robots as robots_mod
from . import signals as sig
from .purposes import AGENTS, CONTENT_SIGNAL_KEY, PAGE_DENY, TDM_PURPOSES, Purpose

__all__ = ["Response", "Signal", "Decision", "Checker", "check"]

Verdict = Literal["allow", "deny", "none"]
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".svg", ".bmp", ".tif", ".tiff")
DEFAULT_UA = "crawl-consent/0.1 (+https://github.com/MinjaeKIM753/crawl-consent)"


@dataclass
class Response:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    text: str = ""


Fetch = Callable[[str], Response]


@dataclass
class Signal:
    source: str
    """robots.txt | content-signal | ai.txt | tdmrep.json | tdm-header | page-meta (meta tags + X-Robots-Tag)"""
    verdict: Verdict
    detail: str


@dataclass
class Decision:
    url: str
    purpose: Purpose
    allowed: bool
    signals: list[Signal]

    @property
    def reasons(self) -> list[Signal]:
        return [s for s in self.signals if s.verdict == "deny"]

    def __bool__(self) -> bool:
        return self.allowed

    def to_dict(self) -> dict:
        return {
            "url": self.url,
            "purpose": self.purpose.value,
            "allowed": self.allowed,
            "signals": [s.__dict__ for s in self.signals],
        }


def urllib_fetch(url: str, timeout: float = 10.0, user_agent: str = DEFAULT_UA) -> Response:
    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read(512 * 1024).decode(r.headers.get_content_charset() or "utf-8", "replace")
            return Response(r.status, _headers(r.headers), body)
    except urllib.error.HTTPError as e:
        return Response(e.code, _headers(e.headers), "")
    except (urllib.error.URLError, TimeoutError, OSError):
        return Response(0)


def _headers(msg) -> dict[str, str]:
    """Keep repeated headers. Sites often send X-Robots-Tag more than once."""
    out: dict[str, str] = {}
    for k, v in (msg.items() if msg is not None else []):
        out[k] = f"{out[k]}\n{v}" if k in out else v
    return out


class Checker:
    """Checks URLs and caches site-level files (robots.txt, ai.txt, tdmrep.json) per origin."""

    def __init__(
        self,
        fetch: Fetch | None = None,
        agents: dict[Purpose, list[str]] | None = None,
        check_page: bool = True,
    ) -> None:
        self.fetch = fetch or urllib_fetch
        self.agents = {**AGENTS, **(agents or {})}
        self.check_page = check_page
        self._site: dict[str, tuple] = {}
        self._pages: dict[str, Response] = {}

    # -- site-level files -------------------------------------------------
    def _site_files(self, origin: str):
        if origin not in self._site:
            r = self.fetch(origin + "/robots.txt")
            robots_status = r.status
            robots = robots_mod.parse(r.text) if r.status == 200 else None
            a = self.fetch(origin + "/ai.txt")
            ai = robots_mod.parse(a.text) if a.status == 200 and "<html" not in a.text[:500].lower() else None
            t = self.fetch(origin + "/.well-known/tdmrep.json")
            tdm = sig.parse_tdmrep_json(t.text) if t.status == 200 else []
            self._site[origin] = (robots_status, robots, ai, tdm)
        return self._site[origin]

    # -- main entry -------------------------------------------------------
    def check(
        self,
        url: str,
        purpose: Purpose | str = Purpose.TRAIN,
        user_agent: str | None = None,
    ) -> Decision:
        purpose = Purpose(purpose)
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        path = robots_mod.encode_path((parts.path or "/") + (f"?{parts.query}" if parts.query else ""))
        agents = [user_agent] if user_agent else self.agents[purpose]
        out: list[Signal] = []

        robots_status, robots, ai, tdm = self._site_files(origin)

        # robots.txt (RFC 9309: 4xx = no restrictions, 5xx/unreachable = assume full disallow).
        # 429 is a rate limit, not a missing file, so it counts as unreachable like Google does.
        if robots is not None:
            denied, allowed_explicit = [], []
            for agent in agents:
                ok, rule, explicit = robots.is_allowed(agent, path)
                if not ok:
                    denied.append(f"{agent} ({'Disallow: ' + rule.pattern if rule else ''})")
                elif explicit and rule is not None:
                    allowed_explicit.append(agent)
            if denied:
                out.append(Signal("robots.txt", "deny", "disallowed for " + ", ".join(denied)))
            else:
                out.append(Signal("robots.txt", "allow", f"allowed for {len(agents)} agent token(s)"))

            key = CONTENT_SIGNAL_KEY[purpose]
            values = {robots.signal_for(a).get(key) for a in agents} - {None}
            if False in values:
                out.append(Signal("content-signal", "deny", f"{key}=no"))
            elif True in values:
                out.append(Signal("content-signal", "allow", f"{key}=yes"))
        elif robots_status >= 500 or robots_status in (0, 429):
            out.append(Signal("robots.txt", "deny", f"robots.txt unreachable (status {robots_status}); RFC 9309 says assume disallow"))
        else:
            out.append(Signal("robots.txt", "none", f"robots.txt not available (status {robots_status}); RFC 9309 treats 4xx as no restrictions"))

        # ai.txt (Spawning) only speaks to AI training
        if ai is not None and purpose == Purpose.TRAIN:
            ok, rule, _ = ai.is_allowed(user_agent or "*", path)
            if not ok:
                out.append(Signal("ai.txt", "deny", f"Disallow: {rule.pattern if rule else ''}"))
            else:
                out.append(Signal("ai.txt", "allow", "path allowed"))

        # TDMRep site file
        tdm_rule = sig.tdmrep_for_path(tdm, path) if tdm else None
        if tdm_rule is not None and purpose in TDM_PURPOSES:
            if tdm_rule.reserved:
                pol = f", policy {tdm_rule.policy}" if tdm_rule.policy else ""
                out.append(Signal("tdmrep.json", "deny", f"tdm-reservation=1 for {tdm_rule.location}{pol}"))
            else:
                out.append(Signal("tdmrep.json", "allow", f"tdm-reservation=0 for {tdm_rule.location}"))

        # The page itself: headers and meta tags
        if self.check_page and not any(s.verdict == "deny" and s.source == "robots.txt" for s in out):
            if url not in self._pages:
                self._pages[url] = self.fetch(url)
            page = self._pages[url]
            if page.status == 200:
                html = page.text if "html" in _ctype(page.headers) else None
                ps = sig.parse_page(html, page.headers)
                if ps.tdm_reserved is not None and purpose in TDM_PURPOSES:
                    out.append(Signal(
                        "tdm-header", "deny" if ps.tdm_reserved else "allow",
                        f"tdm-reservation={'1' if ps.tdm_reserved else '0'}"
                        + (f", policy {ps.tdm_policy}" if ps.tdm_policy else ""),
                    ))
                targets = {"robots"} | {a.lower() for a in agents}
                found: set[str] = set()
                for target in targets:
                    found |= ps.robots.get(target, set())
                deny_set = set(PAGE_DENY[purpose])
                if "noimageai" in deny_set and not parts.path.lower().endswith(IMAGE_EXT):
                    deny_set.discard("noimageai")
                hit = sorted(found & deny_set)
                if hit:
                    out.append(Signal("page-meta", "deny", "directive " + ", ".join(hit)))
                elif found:
                    out.append(Signal("page-meta", "none", "directives present: " + ", ".join(sorted(found))))

        allowed = not any(s.verdict == "deny" for s in out)
        return Decision(url, purpose, allowed, out)


def _ctype(headers: dict[str, str]) -> str:
    for k, v in headers.items():
        if k.lower() == "content-type":
            return v.lower()
    return "text/html"


_default: Checker | None = None


def check(url: str, purpose: Purpose | str = Purpose.TRAIN, user_agent: str | None = None) -> Decision:
    """One-shot check with a module-level cached Checker."""
    global _default
    if _default is None:
        _default = Checker()
    return _default.check(url, purpose, user_agent)
