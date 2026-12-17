"""Step 12: job handlers without a database (U6 NFR Design P8)."""

from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from coursefit_cornell.roster import RefreshOutcome, RefreshReport
from coursefit_server.jobs import handlers
from coursefit_server.jobs.handlers import (
    DEADLINE_MARGIN,
    ROSTER_TIMEOUT,
    remaining_deadline,
    report_counts,
)


def test_deadline_is_remaining_time_minus_margin() -> None:
    context = SimpleNamespace(get_remaining_time_in_millis=lambda: 600_000)
    assert remaining_deadline(context) == timedelta(seconds=600) - DEADLINE_MARGIN
    assert remaining_deadline(object()) == ROSTER_TIMEOUT - DEADLINE_MARGIN
    tiny = SimpleNamespace(get_remaining_time_in_millis=lambda: 500)
    assert remaining_deadline(tiny) == timedelta(seconds=1)


def test_report_counts_are_numbers_only() -> None:
    report = RefreshReport(
        RefreshOutcome.SWAPPED,
        "SP27",
        subjects_total=5,
        subjects_failed=("CS",),
        classes_fetched=11,
        requests_made=6,
    )
    counts = report_counts(report)
    assert counts["swapped"] == 1 and counts["already_running"] == 0
    assert counts["subjects_failed"] == 1 and counts["requests"] == 6
    assert all(isinstance(v, int) for v in counts.values())


def test_unsupported_term_fails_generically(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(RuntimeError, match="^job failed$"):
        handlers.roster_refresh_handler({"term": "FA99"}, object())


def test_job_failure_hides_the_cause(monkeypatch: pytest.MonkeyPatch) -> None:
    class Boom(Exception):
        pass

    def broken(*, migrator: bool) -> Any:
        raise Boom("secret detail postgresql://user:pw@host/db")

    monkeypatch.setattr(handlers, "_platform", broken)
    for handler in (handlers.plan_cleanup_handler, handlers.migrate_handler):
        with pytest.raises(RuntimeError) as caught:
            handler({}, object())
        assert str(caught.value) == "job failed"
        assert caught.value.__cause__ is None and caught.value.__suppress_context__


def test_entry_points_match_the_infrastructure_contract() -> None:
    import coursefit_server.jobs as jobs
    import coursefit_server.lambda_handler as lam

    assert callable(lam.handler)
    for name in ("roster_refresh_handler", "plan_cleanup_handler", "migrate_handler"):
        assert callable(getattr(jobs, name))
