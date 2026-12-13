"""Helpers shared by the C4 tests (Code Generation Step 12)."""

import io
import json
import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from hypothesis import HealthCheck, settings

from coursefit_contracts import Course, CourseKey
from coursefit_contracts.fixtures import CROSS_LISTED_INFO
from coursefit_cornell.catalog.models import RequirementRule, RuleFile
from coursefit_platform.observability.logs import configure_logging

FIXTURES = Path(__file__).parent / "fixtures" / "catalog"
IS_BA_HTML = FIXTURES / "is-ba-2026-27.html"
BUSINESS_MINOR_HTML = FIXTURES / "business-minor-2026-27.html"
CHALLENGE_HTML = FIXTURES / "challenge-page.html"
REPO_ROOT = Path(__file__).resolve().parents[3]
RULES_FILE = REPO_ROOT / "rules" / "2026-27.yaml"

IS_BA_URL = "https://catalog.cornell.edu/programs/information-science-ba/"
BUSINESS_MINOR_URL = "https://catalog.cornell.edu/programs/business-minor/"
URLS = {"is-ba": IS_BA_URL, "business-minor": BUSINESS_MINOR_URL}
HASH_A = "sha256:" + "a" * 64
HASH_B = "sha256:" + "b" * 64

PERF_FACTOR = float(os.environ.get("COURSEFIT_PERF_FACTOR", "1"))
CI = os.environ.get("HYPOTHESIS_PROFILE", "dev") == "ci"
PROPERTY_SETTINGS = settings(
    deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large]
)


def key(text: str) -> CourseKey:
    subject, number = text.split(" ")
    return CourseKey(subject=subject, catalog_number=number)


def rule_data(
    rule_id: str = "business-minor.financial-accounting",
    courses: tuple[Any, ...] | list[Any] = ("AEM 2210", "HADM 2230", "NCC 5500"),
    *,
    status: str = "verified",
    **extra: Any,
) -> dict[str, Any]:
    """A plain-data rule (what the YAML holds); ``extra`` overrides any field."""
    program = rule_id.split(".", 1)[0]
    data: dict[str, Any] = {
        "id": rule_id,
        "program": program,
        "category": rule_id.split(".", 1)[1].replace("-", " ").title(),
        "source_heading": "Section | " + rule_id,
        "source_url": URLS[program] + "#curriculumtextcontainer",
        "source_hash": HASH_A,
        "status": status,
        "courses": [c if isinstance(c, dict) else {"key": c} for c in courses],
    }
    if status == "verified":
        data["verification"] = {"verified_by": "teammate", "verified_on": "2026-12-15"}
    data.update(extra)
    return data


def rule(*args: Any, **kwargs: Any) -> RequirementRule:
    return RequirementRule.model_validate(rule_data(*args, **kwargs))


def file_data(*rules: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "catalog_year": "2026-27",
        "programs": [
            {"id": "business-minor", "name": "Business (Minor)", "source_url": BUSINESS_MINOR_URL},
            {"id": "is-ba", "name": "Information Science (BA)", "source_url": IS_BA_URL},
        ],
        "rules": list(rules),
    }


def rule_file(*rules: dict[str, Any]) -> RuleFile:
    return RuleFile.model_validate(file_data(*rules))


def course(listing: str, *cross: str, course_id: str = "900100-1") -> Course:
    """A valid U0 course with the given listing and cross-listings (synthetic data)."""
    subject, number = listing.split(" ")
    data = CROSS_LISTED_INFO.model_dump()
    data.update(
        id=course_id,
        subject=subject,
        catalog_number=number,
        cross_listings=[key(c).model_dump() for c in cross],
    )
    return Course.model_validate(data)


@contextmanager
def captured_log_lines() -> Iterator[list[dict[str, Any]]]:
    """JSON lines written through U1's production handler; the root logger is restored after."""
    root = logging.getLogger()
    saved_handlers, saved_level = list(root.handlers), root.level
    stream = io.StringIO()
    configure_logging(logging.DEBUG, stream)
    lines: list[dict[str, Any]] = []
    try:
        yield lines
    finally:
        lines.extend(json.loads(line) for line in stream.getvalue().splitlines() if line)
        for handler in list(root.handlers):
            root.removeHandler(handler)
        for handler in saved_handlers:
            root.addHandler(handler)
        root.setLevel(saved_level)
