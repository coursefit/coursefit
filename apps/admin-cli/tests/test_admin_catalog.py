"""Step 6: ``catalog scrape`` and ``catalog check`` (US-7.2, US-7.3; FD E8 to E12)."""

import shutil
import socket
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from u7_support import run_cli

from coursefit_admin.commands.catalog import RESET_ADVICE
from coursefit_cornell.catalog import RuleFile, dump_rule_file, load_rule_file
from coursefit_cornell.testing.strategies import rule_files

FIXTURES = Path(__file__).parent / "fixtures" / "rules"
REPO = Path(__file__).resolve().parents[3]
IS_BA_PAGE = REPO / "packages/coursefit-cornell/tests/fixtures/catalog/is-ba-2026-27.html"


@pytest.fixture(autouse=True)
def no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """The catalog commands must never open a socket (BR-U7-SC-1, Q2)."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise AssertionError("catalog commands must not use the network")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


# ------------------------------------------------------------------ check
def test_e10_check_passes_on_the_pass_fixture() -> None:
    result = run_cli(["catalog", "check", str(FIXTURES / "pass.yaml")])
    assert result.code == 0
    assert result.stdout_lines == [
        "business-minor: 3 verified, 1 unverified: ok",
        "is-ba: 3 verified, 1 unverified: ok",
        "ok",
    ]
    assert result.stderr == ""


@pytest.mark.parametrize(
    ("name", "line"),
    [
        ("too-few.yaml", "is-ba: 1 verified, 2 unverified: too_few_verified"),
        ("too-many.yaml", "is-ba: 4 verified, 0 unverified: too_many_verified"),
    ],
)
def test_e11_check_fails_on_counts(name: str, line: str) -> None:
    result = run_cli(["catalog", "check", str(FIXTURES / name)])
    assert result.code == 1
    assert line in result.stdout_lines
    assert result.stdout_lines[-1] == "failed"


@pytest.mark.parametrize(
    ("name", "error"),
    [
        ("url-outside.yaml", "url_outside_program"),
        ("missing-source-url.yaml", "missing"),
        ("schema-error.yaml", "extra_forbidden"),
    ],
)
def test_e11_check_fails_on_load_errors(name: str, error: str) -> None:
    result = run_cli(["catalog", "check", str(FIXTURES / name)])
    assert result.code == 1
    assert result.stdout == "failed\n"
    assert result.stderr.startswith("error: rule_file_invalid: ")
    assert f"error {error}" in result.stderr


def test_e12_check_missing_path_exits_3(tmp_path: Path) -> None:
    missing = tmp_path / "nope.yaml"
    result = run_cli(["catalog", "check", str(missing)])
    assert result.code == 3
    assert result.stderr == f"error: file_not_found: {missing}\n"
    result = run_cli(["catalog", "check", str(tmp_path)])
    assert result.code == 3
    assert result.stderr.startswith("error: file_unreadable")


@settings(
    max_examples=40, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture]
)
@given(rule_file=rule_files(max_rules=8))
def test_property_check_agrees_with_the_oracle(tmp_path: Path, rule_file: RuleFile) -> None:
    """FD §8 (PBT-03, PBT-07): exit 0 exactly when every program has 2 to 3 verified rules."""
    path = tmp_path / "rules.yaml"
    path.write_text(dump_rule_file(rule_file), encoding="utf-8")
    verified = {p.id: 0 for p in rule_file.programs}
    for rule in rule_file.rules:
        if rule.status == "verified":
            verified[rule.program] += 1
    expected = 0 if all(2 <= n <= 3 for n in verified.values()) else 1
    assert run_cli(["catalog", "check", str(path)]).code == expected


# ------------------------------------------------------------------ scrape
@pytest.mark.parametrize(
    "url",
    ["https://catalog.cornell.edu/programs/information-science-ba/", "HTTP://example.com/x.html"],
)
def test_e8_scrape_refuses_a_url(url: str, tmp_path: Path) -> None:
    rules = tmp_path / "rules.yaml"
    result = run_cli(
        ["catalog", "scrape", "--program", "is-ba", "--html", url, "--rules", str(rules)]
    )
    assert result.code == 2
    assert result.stderr.startswith("error: html_must_be_a_saved_file")
    assert not rules.exists()


def test_scrape_missing_page_exits_3(tmp_path: Path) -> None:
    result = run_cli(
        [
            "catalog",
            "scrape",
            "--program",
            "is-ba",
            "--html",
            str(tmp_path / "x.html"),
            "--rules",
            str(tmp_path / "r.yaml"),
        ]
    )
    assert result.code == 3
    assert result.stderr.startswith("error: file_not_found")


def test_e9_scrape_warns_when_a_verified_rule_is_reset(tmp_path: Path) -> None:
    passing = load_rule_file(FIXTURES / "pass.yaml")
    target = next(r for r in passing.rules if r.program == "is-ba" and r.status == "verified")
    other_hash = "sha256:" + "0" * 64
    assert target.source_hash != other_hash
    changed = RuleFile.model_validate(
        {
            **passing.model_dump(),
            "rules": [
                (
                    r.model_copy(update={"source_hash": other_hash}) if r.id == target.id else r
                ).model_dump()
                for r in passing.rules
            ],
        }
    )
    rules = tmp_path / "rules.yaml"
    rules.write_text(dump_rule_file(changed), encoding="utf-8")
    result = run_cli(
        [
            "catalog",
            "scrape",
            "--program",
            "is-ba",
            "--html",
            str(IS_BA_PAGE),
            "--rules",
            str(rules),
        ]
    )
    assert result.code == 0, result.stderr
    assert "reset_to_unverified: 1" in result.stdout_lines
    assert f"  {target.id}" in result.stdout_lines
    assert result.stderr_lines == [
        f"warning: verified rule {target.id} reset to unverified; {RESET_ADVICE}"
    ]
    after = load_rule_file(rules)
    assert next(r for r in after.rules if r.id == target.id).status == "unverified"
    # IS BA drops from 3 to 2 verified: still within 2-3, so the gate still passes
    check = run_cli(["catalog", "check", str(rules)])
    assert check.code == 0
    assert "is-ba: 2 verified, 27 unverified: ok" in check.stdout_lines


def test_scrape_twice_gives_the_same_file(tmp_path: Path) -> None:
    rules = tmp_path / "rules.yaml"
    shutil.copy(FIXTURES / "pass.yaml", rules)
    argv = [
        "catalog",
        "scrape",
        "--program",
        "is-ba",
        "--html",
        str(IS_BA_PAGE),
        "--rules",
        str(rules),
    ]
    assert run_cli(argv).code == 0
    first = rules.read_bytes()
    second_run = run_cli(argv)
    assert second_run.code == 0
    assert rules.read_bytes() == first
    assert "added: 0" in second_run.stdout_lines
    assert second_run.stderr == ""


def test_scrape_rejects_a_page_that_is_not_a_catalog_page(tmp_path: Path) -> None:
    page = tmp_path / "page.html"
    page.write_text("<html><body><p>hello</p></body></html>", encoding="utf-8")
    rules = tmp_path / "rules.yaml"
    shutil.copy(FIXTURES / "pass.yaml", rules)
    before = rules.read_bytes()
    result = run_cli(
        ["catalog", "scrape", "--program", "is-ba", "--html", str(page), "--rules", str(rules)]
    )
    assert result.code == 1
    assert result.stderr.startswith("error: not_a_catalog_page")
    assert rules.read_bytes() == before  # BR-U7-SC-4
