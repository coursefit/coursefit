"""C7 lexical retrieval over one roster snapshot."""

import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Protocol

from coursefit_contracts import Course


@dataclass(frozen=True)
class ScoredCourse:
    course_id: str
    score: float


class Retriever(Protocol):
    def search(
        self, terms: Iterable[str], *, limit: int, restrict_to: set[str] | None = None
    ) -> list[ScoredCourse]: ...


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold())


class Bm25Retriever:
    def __init__(self, courses: Iterable[Course]) -> None:
        self._lengths: dict[str, int] = {}
        self._postings: dict[str, dict[str, int]] = defaultdict(dict)
        for course in courses:
            counts = Counter(_tokens(f"{course.title} {course.description}"))
            self._lengths[course.id] = counts.total()
            for term, frequency in counts.items():
                self._postings[term][course.id] = frequency
        self._average = sum(self._lengths.values()) / max(len(self._lengths), 1) or 1.0

    @classmethod
    def build(cls, courses: Iterable[Course]) -> "Bm25Retriever":
        return cls(courses)

    def search(
        self, terms: Iterable[str], *, limit: int, restrict_to: set[str] | None = None
    ) -> list[ScoredCourse]:
        scores: dict[str, float] = defaultdict(float)
        size = len(self._lengths)
        for term in sorted({token for phrase in terms for token in _tokens(phrase)}):
            postings = self._postings.get(term, {})
            inverse_frequency = math.log1p((size - len(postings) + 0.5) / (len(postings) + 0.5))
            for course_id, frequency in postings.items():
                if restrict_to is not None and course_id not in restrict_to:
                    continue
                normalized = 1.2 * (0.25 + 0.75 * self._lengths[course_id] / self._average)
                scores[course_id] += inverse_frequency * frequency * 2.2 / (frequency + normalized)
        ranked = sorted(scores, key=lambda course_id: (-scores[course_id], course_id))
        return [ScoredCourse(course_id, scores[course_id]) for course_id in ranked[: max(0, limit)]]
