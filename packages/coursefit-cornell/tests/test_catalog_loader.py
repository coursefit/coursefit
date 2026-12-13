"""Unit tests: strict loading, fail closed, safe error messages (BR-C4-LD-1, LD-8; NFR Design §4, §5)."""

from pathlib import Path

import pytest
import yaml
from c4_support import file_data, rule_data

from coursefit_cornell.catalog.errors import RuleFileError
from coursefit_cornell.catalog.loader import (
    MAX_FILE_BYTES,
    StrictCSafeLoader,
    _parse_yaml,
    file_sha256,
    load_rule_file,
    load_rule_file_with_hash,
    parse_rule_file,
)
from coursefit_cornell.catalog.writer import dump_rule_file

MARKER = "ZZMARKERZZ"
"""A value that must never appear in an error message."""


def _valid_yaml() -> str:
    return yaml.safe_dump(file_data(rule_data()), sort_keys=False)


def _error(data: bytes) -> RuleFileError:
    with pytest.raises(RuleFileError) as info:
        parse_rule_file(data)
    return info.value


def test_valid_file_loads() -> None:
    parsed = parse_rule_file(_valid_yaml().encode())
    assert parsed.rules[0].id == "business-minor.financial-accounting"


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("a: &x 1\nb: *x\n", "yaml_alias"),
        ("a: &x 1\n", "yaml_alias"),
        ("a: 1\na: 2\n", "duplicate_key"),
        ("a: !!python/object:os.system {}\n", "yaml_tag"),
        ("a: !!python/name:os.system ''\n", "yaml_tag"),
        ("a: !!str 1\n", "yaml_tag"),
        ("a: !custom 1\n", "yaml_tag"),
        ("base: {x: 1}\nother:\n  <<: {x: 2}\n", "yaml_merge_key"),
        ("1: a\n", "non_string_key"),
        ("a: [1, 2\n", "yaml_syntax"),
        ("- a\n- b\n", "not_a_mapping"),
        ("", "not_a_mapping"),
    ],
)
def test_hostile_yaml_is_refused(text: str, code: str) -> None:
    assert _error(text.encode()).error == code


def test_alias_reports_position() -> None:
    error = _error(b"a: 1\nb: &x 2\n")
    assert (error.line, error.column) == (2, 4)
    assert str(error) == "rule file invalid: field file, error yaml_alias, line 2, column 4"


def test_size_cap_and_encoding(tmp_path: Path) -> None:
    big = tmp_path / "big.yaml"
    big.write_bytes(b"#" * (MAX_FILE_BYTES + 1))
    with pytest.raises(RuleFileError, match="file_too_large"):
        load_rule_file(big)
    assert _error(b"#" * (MAX_FILE_BYTES + 1)).error == "file_too_large"
    assert _error(b"a: \xff\xfe\n").error == "not_utf8"
    with pytest.raises(RuleFileError, match="file_unreadable"):
        load_rule_file(tmp_path / "missing.yaml")


def test_exactly_one_mib_is_read(tmp_path: Path) -> None:
    text = _valid_yaml()
    path = tmp_path / "ok.yaml"
    path.write_bytes(text.encode() + b"#" * (MAX_FILE_BYTES - len(text.encode()) - 1) + b"\n")
    assert len(path.read_bytes()) == MAX_FILE_BYTES
    load_rule_file(path)


def test_hash_is_of_the_file_bytes(tmp_path: Path) -> None:
    path = tmp_path / "rules.yaml"
    path.write_bytes(_valid_yaml().encode())
    parsed, digest = load_rule_file_with_hash(path)
    assert digest == file_sha256(path.read_bytes())
    assert digest.startswith("sha256:") and len(digest) == 71
    assert parsed == load_rule_file(path)


@pytest.mark.parametrize(
    ("rule", "field", "code"),
    [
        (rule_data(conditions=[{"kind": MARKER}]), "rules.0.conditions.0.kind", "enum"),
        (rule_data(category="<" + MARKER + ">"), "rules.0.category", "text_not_allowed"),
        (rule_data(courses=[{"key": MARKER}]), "rules.0.courses.0.key", "course_key_format"),
        (rule_data(source_url="http://" + MARKER), "rules.0.source_url", "url_not_catalog"),
        (rule_data(unmapped_notes=[MARKER]), "rules.0", "not_verifiable"),
        ({**rule_data(), MARKER.lower(): 1}, "rules.0.unknown_field", "extra_forbidden"),
    ],
)
def test_errors_never_quote_the_file(rule: dict[str, object], field: str, code: str) -> None:
    error = _error(yaml.safe_dump(file_data(rule)).encode())
    assert (error.field, error.error) == (field, code)
    assert error.rule_id == "business-minor.financial-accounting"
    assert MARKER not in str(error) and MARKER.lower() not in str(error)


def test_invalid_rule_id_is_not_echoed() -> None:
    error = _error(yaml.safe_dump(file_data(rule_data(id="Bad ID " + MARKER))).encode())
    assert error.rule_id is None
    assert MARKER not in str(error)


def test_duplicate_rule_id_names_path() -> None:
    error = _error(yaml.safe_dump(file_data(rule_data(), rule_data())).encode())
    assert (error.error, error.field, error.rule_id) == (
        "duplicate_rule_id",
        "rules.1.id",
        "business-minor.financial-accounting",
    )


def test_error_values_are_sanitized() -> None:
    error = RuleFileError(error="Bad Code!", field="rules.0.<x>", rule_id="NOT VALID")
    assert (error.error, error.field, error.rule_id) == ("invalid_code", "file", None)


def test_canonical_output_loads_back() -> None:
    parsed = parse_rule_file(_valid_yaml().encode())
    assert parse_rule_file(dump_rule_file(parsed).encode()) == parsed


HOSTILE = [
    "a: &x 1\nb: *x\n",
    "a: 1\nb: &x 2\n",
    "a: 1\na: 2\n",
    "a: !!python/object:os.system {}\n",
    "a: !custom 1\n",
    "base: {x: 1}\nother:\n  <<: {x: 2}\n",
    "1: a\n",
    "a: [1, 2\n",
    "a:\n  - b\n  - c: d\n    c: e\n",
]


def _outcome(text: str, use_libyaml: bool) -> object:
    try:
        return _parse_yaml(text, use_libyaml=use_libyaml)
    except RuleFileError as exc:
        return (exc.error, exc.line, exc.column)


@pytest.mark.skipif(StrictCSafeLoader is None, reason="PyYAML built without libyaml")
@pytest.mark.parametrize("text", [*HOSTILE, "a: 1\nb: [x, 'y: z']\n"])
def test_libyaml_and_pure_python_paths_agree(text: str) -> None:
    """Same data, or the same error code and position, from both parsers (Step 15)."""
    assert _outcome(text, True) == _outcome(text, False)


def test_both_paths_parse_the_repository_file() -> None:
    from c4_support import RULES_FILE

    text = RULES_FILE.read_text("utf-8")
    assert _parse_yaml(text, use_libyaml=True) == _parse_yaml(text, use_libyaml=False)
