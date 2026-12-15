"""Answers the model's follow-up questions from a fixed profile (BR-RESP-1 to 4; risk R5, Q3 A).

The responder never calls a model and keeps no state, so the same question always gets the
same answer, for every model (NFR-U8-R4).
"""

import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from coursefit_bench.scenarios import StudentProfile

DEFAULT_MATCH = "default"


@dataclass(frozen=True)
class ResponderAnswer:
    text: str
    matched: str
    """The keyword that matched, or ``"default"``."""


class ProfileResponder(Protocol):
    def answer(self, profile: StudentProfile, question: str) -> ResponderAnswer: ...


@lru_cache(maxsize=1024)
def _pattern(keyword: str) -> re.Pattern[str]:
    """Whole word or phrase, any case; spaces in a phrase match any run of whitespace."""
    words = [re.escape(word) for word in keyword.split()]
    return re.compile(r"(?<!\w)" + r"\s+".join(words) + r"(?!\w)", re.IGNORECASE)


class ScriptedResponder:
    """Entries in file order; first match wins (BR-RESP-2); otherwise the default (BR-RESP-3)."""

    def answer(self, profile: StudentProfile, question: str) -> ResponderAnswer:
        for entry in profile.answers:
            for keyword in entry.keywords:
                if _pattern(keyword).search(question):
                    return ResponderAnswer(text=entry.answer, matched=keyword)
        return ResponderAnswer(text=profile.default_answer, matched=DEFAULT_MATCH)
