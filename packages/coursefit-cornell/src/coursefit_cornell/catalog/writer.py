"""Byte-stable YAML writing of the rule file (BR-C4-SC-6; NFR Design §4; C4-NFR-M2).

The models are turned into plain ordered mappings (fields in declaration order;
``None``, empty tuples, and an empty ``review`` left out; course keys as
``"AEM 2210"``), then written by ``CanonicalDumper``: block style, no key
sorting, no line wrapping, no anchors or aliases, Unicode as is, LF endings.
The strict loader can always read the output back.
"""

from datetime import date
from enum import Enum
from typing import Any, Final

import yaml
from pydantic import BaseModel

from coursefit_contracts import CourseKey
from coursefit_cornell.catalog.conditions import format_course_key
from coursefit_cornell.catalog.models import Review, RuleFile

HEADER: Final = (
    "# CourseFit requirement rules for the 2026-27 catalog (C4).\n"
    "# Written by the C4 scraper. Reviewers edit only `review`, `status`, `verification`,\n"
    "# an unverified rule's `id`, and `source_heading` (BR-C4-SC-8). Review notes go in the PR.\n"
)


class CanonicalDumper(yaml.SafeDumper):
    """``SafeDumper`` that never emits anchors or aliases and indents nested lists."""

    def ignore_aliases(self, data: Any) -> bool:
        return True

    def increase_indent(self, flow: bool = False, indentless: bool = False) -> None:
        super().increase_indent(flow, False)


def _plain(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, CourseKey):
        return format_course_key(value)
    if isinstance(value, Review) and value.is_empty:
        return None
    if isinstance(value, BaseModel):
        out: dict[str, Any] = {}
        for name in type(value).model_fields:
            item = _plain(getattr(value, name))
            if item is None or item == []:
                continue
            out[name] = item
        return out
    if isinstance(value, tuple | list):
        return [_plain(item) for item in value]
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, str | int | date):  # bool is an int
        return value
    raise TypeError(f"unsupported value in rule file: {type(value).__name__}")


def dump_rule_file(rule_file: RuleFile) -> str:
    """The canonical text of ``rule_file``: the same input always gives the same bytes."""
    body = yaml.dump(
        _plain(rule_file),
        Dumper=CanonicalDumper,
        default_flow_style=False,
        sort_keys=False,
        allow_unicode=True,
        width=1_000_000,
        indent=2,
        line_break="\n",
        explicit_start=False,
    )
    return HEADER + body
