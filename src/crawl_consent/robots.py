"""robots.txt parsing per RFC 9309, plus Content-Signal lines.

Python's urllib.robotparser does not implement `*` / `$` wildcards or the
longest-match rule, so this module ships its own small parser.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class Rule:
    allow: bool
    pattern: str

    def matches(self, path: str) -> bool:
        return _pattern_regex(self.pattern).match(path) is not None

    @property
    def specificity(self) -> int:
        # RFC 9309: the most specific (longest) match wins.
        return len(self.pattern)


@dataclass
class Group:
    agents: list[str] = field(default_factory=list)
    rules: list[Rule] = field(default_factory=list)


@dataclass
class RobotsTxt:
    groups: list[Group] = field(default_factory=list)
    content_signals: dict[str, dict[str, bool]] = field(default_factory=dict)
    """Content-Signal values keyed by lower-cased user-agent ('*' for global)."""

    def group_for(self, agent: str) -> Group | None:
        """Return the group that applies to `agent` (product token match, else `*`)."""
        token = agent.strip().lower()
        exact = [g for g in self.groups if token in (a.lower() for a in g.agents)]
        if exact:
            return _merge(exact)
        star = [g for g in self.groups if "*" in g.agents]
        return _merge(star) if star else None

    def is_allowed(self, agent: str, path: str) -> tuple[bool, Rule | None, bool]:
        """Return (allowed, deciding_rule, agent_named_explicitly)."""
        group = self.group_for(agent)
        if group is None:
            return True, None, False
        explicit = "*" not in group.agents
        if path in ("/robots.txt",):
            return True, None, explicit
        best: Rule | None = None
        for rule in group.rules:
            if rule.pattern == "":
                continue  # "Disallow:" with no value allows everything
            if rule.matches(path):
                if (
                    best is None
                    or rule.specificity > best.specificity
                    or (rule.specificity == best.specificity and rule.allow and not best.allow)
                ):
                    best = rule
        return (True if best is None else best.allow), best, explicit

    def signal_for(self, agent: str) -> dict[str, bool]:
        """Content-Signal values that apply to `agent` (agent-specific overrides global)."""
        merged = dict(self.content_signals.get("*", {}))
        merged.update(self.content_signals.get(agent.lower(), {}))
        return merged


def _merge(groups: list[Group]) -> Group:
    out = Group(agents=[a for g in groups for a in g.agents])
    for g in groups:
        out.rules.extend(g.rules)
    return out


_regex_cache: dict[str, re.Pattern[str]] = {}


def _pattern_regex(pattern: str) -> re.Pattern[str]:
    cached = _regex_cache.get(pattern)
    if cached is not None:
        return cached
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = "".join(".*" if ch == "*" else re.escape(ch) for ch in body)
    compiled = re.compile(regex + ("$" if anchored else ""), re.DOTALL)
    _regex_cache[pattern] = compiled
    return compiled


def parse_content_signal(value: str) -> dict[str, bool]:
    """Parse `search=yes, ai-train=no, ai-input=no` into {name: bool}."""
    out: dict[str, bool] = {}
    for part in value.split(","):
        if "=" not in part:
            continue
        key, val = (s.strip().lower() for s in part.split("=", 1))
        if val in ("yes", "y", "true", "1"):
            out[key] = True
        elif val in ("no", "n", "false", "0"):
            out[key] = False
    return out


def encode_path(path: str) -> str:
    """Percent-encode non-ASCII characters as UTF-8 (RFC 9309 section 2.2.2)."""
    if path.isascii():
        return path
    return "".join(c if c.isascii() else "".join(f"%{b:02X}" for b in c.encode("utf-8")) for c in path)


_KEYS = {"user-agent", "allow", "disallow", "content-signal"}
_TOKEN = re.compile(r"[A-Za-z_\-]+")


def product_token(agent: str) -> str:
    """'FOO BAR/1.0' -> 'FOO'. RFC 9309 matches on the product token, case-insensitively."""
    agent = agent.strip()
    if agent == "*":
        return "*"
    m = _TOKEN.match(agent)
    return m[0] if m else ""


def parse(text: str) -> RobotsTxt:
    robots = RobotsTxt()
    current: Group | None = None
    last_was_agent = False
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if ":" in line:
            key, value = (s.strip() for s in line.split(":", 1))
        else:
            # "disallow /" with the colon missing: accepted when the key is one we know.
            parts = line.split(None, 1)
            if len(parts) != 2 or parts[0].lower() not in _KEYS:
                continue
            key, value = parts[0], parts[1].strip()
        key = key.lower()
        if key == "user-agent":
            if current is None or not last_was_agent:
                current = Group()
                robots.groups.append(current)
            current.agents.append(product_token(value) or value)
            last_was_agent = True
            continue
        if key not in ("allow", "disallow", "content-signal"):
            continue  # unknown lines neither start nor end a group
        last_was_agent = False
        if key in ("allow", "disallow"):
            if current is None:
                continue
            path = encode_path(value)
            if path and not path.startswith(("/", "*")):
                path = "/" + path
            current.rules.append(Rule(allow=(key == "allow"), pattern=path))
        elif key == "content-signal":
            agents = current.agents if current is not None else ["*"]
            for agent in agents:
                robots.content_signals.setdefault(agent.lower(), {}).update(
                    parse_content_signal(value)
                )
    return robots
