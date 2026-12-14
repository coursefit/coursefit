"""Helpers shared by the C5 tests."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from coursefit_contracts import Course
from coursefit_cornell.roster import map_class, parse_raw_class
from coursefit_platform.db.database import Database
from coursefit_platform.db.secrets import DbCredentials, SecretStr, StaticCredentials

ROSTER_FIXTURES = Path(__file__).parent / "fixtures" / "roster"
FIXTURE_CLASSES = sorted(
    p.stem for p in ROSTER_FIXTURES.glob("*_*_*.json") if not p.stem.startswith("search_")
)


def raw(name: str) -> dict[str, Any]:
    """One real SP27 class object by fixture name, e.g. ``"biog_1500_lec_lab"``."""
    data: dict[str, Any] = json.loads((ROSTER_FIXTURES / f"{name}.json").read_text())
    return data


def mapped(name: str) -> Course:
    return map_class(parse_raw_class(raw(name)))


def subjects_response() -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROSTER_FIXTURES / "subjects_SP27.json").read_text())
    return data


def search_response(subject: str) -> dict[str, Any]:
    path = ROSTER_FIXTURES / f"search_SP27_{subject}.json"
    if path.exists():
        data: dict[str, Any] = json.loads(path.read_text())
        return data
    return {"status": "success", "data": {"classes": []}, "message": None}


def all_fixture_courses() -> list[Course]:
    return [mapped(name) for name in FIXTURE_CLASSES]


class FakeClock:
    """A monotonic clock and sleeper that never really waits."""

    def __init__(self) -> None:
        self.now = 1000.0
        self.slept: list[float] = []

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.now += seconds


class FakeSource:
    """A ``RosterSource`` that returns scripted subjects and classes (or failures)."""

    def __init__(
        self,
        subjects: list[str],
        classes: dict[str, list[dict[str, Any]]],
        failing: set[str] | None = None,
        clock: FakeClock | None = None,
        seconds_per_request: float = 1.0,
    ) -> None:
        self._subjects = subjects
        self._classes = classes
        self._failing = failing or set()
        self._clock = clock
        self._step = seconds_per_request
        self.requests_made = 0

    def _tick(self) -> None:
        self.requests_made += 1
        if self._clock is not None:
            self._clock.now += self._step

    async def subjects(self, roster: str) -> list[str]:
        self._tick()
        return list(self._subjects)

    async def search_classes(self, roster: str, subject: str) -> list[Mapping[str, Any]]:
        from coursefit_cornell.roster import RosterRequestError

        self._tick()
        if subject in self._failing:
            raise RosterRequestError("http_503")
        return list(self._classes.get(subject, []))


def pg_credentials(pg: dict[str, Any], user: str, password: str) -> DbCredentials:
    return DbCredentials(
        host=pg["host"],
        port=pg["port"],
        dbname=pg["dbname"],
        username=user,
        password=SecretStr(password),
    )


def new_app_db(env: dict[str, Any]) -> Database:
    """A new app-role session for the roster test database (closed by the caller)."""
    creds = pg_credentials(
        env["pg"], "coursefit_app", env["passwords"]["coursefit_app"].get_secret_value()
    )
    return Database(StaticCredentials(creds), profile="request", sslmode="disable")
