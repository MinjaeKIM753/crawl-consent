"""Decide whether a URL may be crawled for AI training, search, or RAG."""

from .core import Checker, Decision, Response, Signal, check
from .purposes import AGENTS, Purpose

__all__ = ["check", "Checker", "Decision", "Signal", "Response", "Purpose", "AGENTS"]
__version__ = "0.1.0"
