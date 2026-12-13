"""Strict, fail-closed loading of the rule file (BR-C4-LD-1 to LD-10; NFR Design §3, §5).

1. Read at most 1 MiB + 1 byte, and reject a larger file before parsing (C4-NFR-L1).
2. Decode as strict UTF-8.
3. Parse strictly: no anchors or aliases, merge keys, explicit tags, repeated keys,
   or non-string keys. With libyaml (bundled in the PyYAML wheels), a C event scan
   rejects aliases, anchors and tags, and ``StrictCSafeLoader`` builds the data with
   the same Python key checks; without it, the pure-Python ``StrictSafeLoader`` does
   both (C4-NFR-P2, Code Generation Step 15).
4. Validate into ``RuleFile``.

Every failure is a ``RuleFileError`` whose message holds only an error code, a
field path built from model field names and list indexes, a valid rule ID, and a
line and column. No value from the file is ever quoted.
"""

import hashlib
import re
from collections.abc import Hashable
from pathlib import Path
from typing import Any, Final

import yaml
from pydantic import BaseModel, ValidationError
from yaml.constructor import ConstructorError, SafeConstructor
from yaml.events import AliasEvent, CollectionStartEvent, NodeEvent, ScalarEvent
from yaml.nodes import MappingNode, Node

from coursefit_cornell.catalog import models
from coursefit_cornell.catalog.errors import RuleFileError
from coursefit_cornell.catalog.models import RuleFile

MAX_FILE_BYTES: Final = 1024 * 1024
"""C4-NFR-L1: 1 MiB."""

_RULE_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_PATH = re.compile(r"^[a-z_][a-z0-9_.]{0,127}$")
_MERGE_TAG: Final = "tag:yaml.org,2002:merge"


class _Rejected(Exception):
    """Internal: the YAML uses a construct the strict loader refuses."""

    def __init__(self, code: str, node: Node | NodeEvent | None) -> None:
        super().__init__(code)
        self.code = code
        mark = node.start_mark if node is not None else None
        self.line = mark.line + 1 if mark is not None else None
        self.column = mark.column + 1 if mark is not None else None


def _check_event(event: object) -> None:
    """Refuse aliases, anchors, and explicit tags (``!`` alone is a plain non-specific tag)."""
    if isinstance(event, AliasEvent):
        raise _Rejected("yaml_alias", event)
    if isinstance(event, NodeEvent) and event.anchor is not None:
        raise _Rejected("yaml_alias", event)
    if isinstance(event, ScalarEvent | CollectionStartEvent) and event.tag not in (None, "!"):
        raise _Rejected("yaml_tag", event)


class _StrictMappings(SafeConstructor):
    """Mapping construction without merge keys, repeated keys, or non-string keys."""

    def construct_mapping(self, node: MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        if not isinstance(node, MappingNode):
            raise _Rejected("not_a_mapping", node)
        result: dict[Hashable, Any] = {}
        for key_node, value_node in node.value:
            if key_node.tag == _MERGE_TAG:
                raise _Rejected("yaml_merge_key", key_node)
            key = self.construct_object(key_node, deep=deep)
            if not isinstance(key, str):
                raise _Rejected("non_string_key", key_node)
            if key in result:
                raise _Rejected("duplicate_key", key_node)
            result[key] = self.construct_object(value_node, deep=deep)
        return result


class StrictSafeLoader(_StrictMappings, yaml.SafeLoader):
    """Pure-Python ``SafeLoader`` without anchors, aliases, merge keys, explicit tags, or repeated keys."""

    def compose_node(self, parent: Node | None, index: int) -> Node | None:
        _check_event(self.peek_event())  # type: ignore[no-untyped-call]
        return super().compose_node(parent, index)


_CSafeLoader: type[Any] | None = getattr(yaml, "CSafeLoader", None)
StrictCSafeLoader: type[Any] | None = (
    type("StrictCSafeLoader", (_StrictMappings, _CSafeLoader), {})
    if _CSafeLoader is not None
    else None
)
"""libyaml parsing with the same key checks; its events are scanned first (``_parse_yaml``)."""


# ---------------------------------------------------------------- reading
def read_capped(path: Path) -> bytes:
    """Read the file, refusing anything over 1 MiB before parsing (C4-NFR-L1)."""
    try:
        with path.open("rb") as handle:
            data = handle.read(MAX_FILE_BYTES + 1)
    except OSError as exc:
        raise RuleFileError(error="file_unreadable") from exc
    if len(data) > MAX_FILE_BYTES:
        raise RuleFileError(error="file_too_large")
    return data


def file_sha256(data: bytes) -> str:
    """``sha256:`` plus the hex digest of the file bytes, for the startup log (C4-NFR-O1)."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def parse_rule_file(data: bytes) -> RuleFile:
    """Decode, parse, and validate rule-file bytes. Raises ``RuleFileError``."""
    if len(data) > MAX_FILE_BYTES:
        raise RuleFileError(error="file_too_large")
    try:
        text = data.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise RuleFileError(error="not_utf8") from exc
    raw = _parse_yaml(text)
    if not isinstance(raw, dict):
        raise RuleFileError(error="not_a_mapping")
    try:
        return RuleFile.model_validate(raw)
    except ValidationError as exc:
        raise _validation_error(exc, raw) from None


def load_rule_file(path: Path) -> RuleFile:
    """Read and validate the whole rule file, every status included (BR-C4-LD-1 to LD-10)."""
    return parse_rule_file(read_capped(path))


def load_rule_file_with_hash(path: Path) -> tuple[RuleFile, str]:
    """``load_rule_file`` plus the file's SHA-256, for ``FileRuleCatalog.from_file``."""
    data = read_capped(path)
    return parse_rule_file(data), file_sha256(data)


def _parse_yaml(text: str, *, use_libyaml: bool = True) -> object:
    """Strict parse; ``use_libyaml=False`` forces the pure-Python path (parity tests)."""
    loader: Any
    if use_libyaml and StrictCSafeLoader is not None and _CSafeLoader is not None:
        try:
            for event in yaml.parse(text, Loader=_CSafeLoader):
                _check_event(event)
        except _Rejected as exc:
            raise RuleFileError(error=exc.code, line=exc.line, column=exc.column) from None
        except yaml.MarkedYAMLError as exc:
            mark = exc.problem_mark
            raise RuleFileError(
                error="yaml_syntax",
                line=mark.line + 1 if mark else None,
                column=mark.column + 1 if mark else None,
            ) from None
        except yaml.YAMLError:
            raise RuleFileError(error="yaml_syntax") from None
        loader = StrictCSafeLoader(text)
    else:
        loader = StrictSafeLoader(text)
    try:
        return loader.get_single_data()
    except _Rejected as exc:
        raise RuleFileError(error=exc.code, line=exc.line, column=exc.column) from None
    except ConstructorError as exc:  # an unknown tag SafeLoader can't build
        mark = exc.problem_mark
        raise RuleFileError(
            error="yaml_tag",
            line=mark.line + 1 if mark else None,
            column=mark.column + 1 if mark else None,
        ) from None
    except yaml.MarkedYAMLError as exc:
        mark = exc.problem_mark
        raise RuleFileError(
            error="yaml_syntax",
            line=mark.line + 1 if mark else None,
            column=mark.column + 1 if mark else None,
        ) from None
    except (yaml.YAMLError, RecursionError):
        raise RuleFileError(error="yaml_syntax") from None
    finally:
        loader.dispose()


# ---------------------------------------------------------------- safe error reports
def _field_names() -> frozenset[str]:
    names: set[str] = {"subject", "catalog_number"}
    for value in vars(models).values():
        if isinstance(value, type) and issubclass(value, BaseModel):
            names.update(value.model_fields)
    return frozenset(names)


_FIELD_NAMES: Final = _field_names()


def _safe_path(loc: tuple[int | str, ...], error_type: str) -> str:
    """Join ``loc`` keeping only list indexes and known field names (never file text)."""
    parts: list[str] = []
    for position, segment in enumerate(loc):
        if isinstance(segment, int):
            parts.append(str(segment))
        elif segment in _FIELD_NAMES and not (
            error_type == "extra_forbidden" and position == len(loc) - 1
        ):
            parts.append(segment)
        elif error_type == "extra_forbidden" and position == len(loc) - 1:
            parts.append("unknown_field")
        # Other segments (union member tags, validator names) are dropped.
    path = ".".join(parts)
    return path if path and _PATH.fullmatch(path) else "file"


def _rule_id_at(raw: dict[Any, Any], loc: tuple[int | str, ...]) -> str | None:
    if len(loc) < 2 or loc[0] != "rules" or not isinstance(loc[1], int):
        return None
    rules = raw.get("rules")
    if not isinstance(rules, list) or not 0 <= loc[1] < len(rules):
        return None
    rule = rules[loc[1]]
    candidate = rule.get("id") if isinstance(rule, dict) else None
    return candidate if isinstance(candidate, str) and _RULE_ID.fullmatch(candidate) else None


def _validation_error(exc: ValidationError, raw: dict[Any, Any]) -> RuleFileError:
    first = exc.errors(include_url=False, include_input=False, include_context=True)[0]
    error_type = str(first["type"])
    loc = tuple(first["loc"])
    field = _safe_path(loc, error_type)
    rule_id = _rule_id_at(raw, loc)
    ctx = first.get("ctx") or {}
    ctx_path = ctx.get("path")
    if isinstance(ctx_path, str) and _PATH.fullmatch(ctx_path):
        field = ctx_path
    ctx_rule = ctx.get("rule_id")
    if isinstance(ctx_rule, str) and _RULE_ID.fullmatch(ctx_rule):
        rule_id = ctx_rule
    if field == "file" and rule_id is not None and len(loc) >= 2 and isinstance(loc[1], int):
        field = f"rules.{loc[1]}"
    return RuleFileError(error=error_type, field=field, rule_id=rule_id)
