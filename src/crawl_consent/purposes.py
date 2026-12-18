"""What each purpose means, and which crawler tokens publishers use to opt out of it.

Token lists are defaults as of Dec 2026. Pass your own `agents=` to `check()` to
override them, e.g. with your crawler's real user-agent token.
"""

from __future__ import annotations

from enum import Enum


class Purpose(str, Enum):
    TRAIN = "train"
    """Collecting content to train or fine-tune models."""
    SEARCH = "search"
    """Building a search index (classic or AI search) that links back."""
    RAG = "rag"
    """Fetching content at answer time to ground a model's response (AI input)."""


AGENTS: dict[Purpose, list[str]] = {
    Purpose.TRAIN: [
        "GPTBot",
        "ClaudeBot",
        "Google-Extended",
        "Applebot-Extended",
        "CCBot",
        "Meta-ExternalAgent",
        "Bytespider",
        "Amazonbot",
        "cohere-training-data-crawler",
    ],
    Purpose.SEARCH: [
        "Googlebot",
        "Bingbot",
        "OAI-SearchBot",
        "Claude-SearchBot",
        "PerplexityBot",
        "Yeti",  # Naver
        "Daum",
    ],
    Purpose.RAG: [
        "ChatGPT-User",
        "Claude-User",
        "Perplexity-User",
        "Google-Extended",
    ],
}

# Cloudflare Content Signals Policy keys (https://contentsignals.org)
CONTENT_SIGNAL_KEY: dict[Purpose, str] = {
    Purpose.TRAIN: "ai-train",
    Purpose.SEARCH: "search",
    Purpose.RAG: "ai-input",
}

# Page directives that opt out of each purpose.
PAGE_DENY: dict[Purpose, set[str]] = {
    Purpose.TRAIN: {"noai", "noimageai"},
    Purpose.SEARCH: {"noindex", "none"},
    Purpose.RAG: {"noai"},
}

# Purposes that count as text-and-data mining under TDMRep / EU DSM Art. 4.
TDM_PURPOSES = {Purpose.TRAIN, Purpose.RAG}
