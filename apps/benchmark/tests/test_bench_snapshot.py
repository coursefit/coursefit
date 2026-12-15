"""Snapshot build and load (CG Q1, Q2; NFR-U8-S3).

respx serves C5's saved roster responses, so no test touches the network.
"""

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
import respx

from coursefit_bench.errors import SnapshotError
from coursefit_bench.snapshot import build_snapshot, load_snapshot
from coursefit_cornell.roster import BASE_URL, RateLimiter, RosterClient

ROSTER_FIXTURES = (
    Path(__file__).parents[3] / "packages" / "coursefit-cornell" / "tests" / "fixtures" / "roster"
)


def search(subject: str) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((ROSTER_FIXTURES / f"search_SP27_{subject}.json").read_text())
    return data


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    async def sleep(self, seconds: float) -> None:
        self.now += seconds


def make_client() -> RosterClient:
    clock = _Clock()
    return RosterClient(
        http=httpx.AsyncClient(base_url=BASE_URL),
        limiter=RateLimiter(clock=clock, sleep=clock.sleep),
        sleep=clock.sleep,
        clock=clock,
    )


@respx.mock(base_url=BASE_URL)
async def test_build_then_load_round_trips(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    for subject in ("INFO", "CS"):
        respx_mock.get(
            "search/classes.json", params={"roster": "SP27", "subject": subject}
        ).respond(json=search(subject))
    out = tmp_path / "data" / "roster.json"
    client = make_client()
    built = await build_snapshot(["INFO", "CS", "INFO"], out=out, client=client)
    await client.aclose()

    loaded = load_snapshot(out)
    assert built.course_count == len(loaded.courses) == 8
    assert built.classes_fetched == 8
    assert built.requests_made == 2  # the repeated INFO is fetched once
    assert built.sha256 == loaded.sha256
    assert [c.id for c in loaded.courses] == sorted(c.id for c in loaded.courses)
    assert {c.subject for c in loaded.courses} == {"INFO", "CS"}


@respx.mock(base_url=BASE_URL)
async def test_unmappable_classes_are_skipped(respx_mock: respx.MockRouter, tmp_path: Path) -> None:
    body = search("INFO")
    body["data"]["classes"].append({"subject": "INFO"})  # lacks every field C5 needs
    respx_mock.get("search/classes.json").respond(json=body)
    client = make_client()
    built = await build_snapshot(["INFO"], out=tmp_path / "r.json", client=client)
    await client.aclose()
    assert built.course_count == 4
    assert sum(built.skipped_by_reason.values()) == 1


async def test_existing_file_is_kept_without_force(tmp_path: Path) -> None:
    out = tmp_path / "r.json"
    out.write_text("[]")
    with pytest.raises(SnapshotError, match="already exists"):
        await build_snapshot(["INFO"], out=out, client=make_client())
    assert out.read_text() == "[]"


@respx.mock(base_url=BASE_URL)
async def test_no_usable_courses_writes_nothing(
    respx_mock: respx.MockRouter, tmp_path: Path
) -> None:
    respx_mock.get("search/classes.json").respond(
        json={"status": "success", "data": {"classes": []}}
    )
    out = tmp_path / "r.json"
    client = make_client()
    with pytest.raises(SnapshotError, match="no usable courses"):
        await build_snapshot(["INFO"], out=out, client=client)
    await client.aclose()
    assert not out.exists()


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (None, "not found"),
        ("not json", "invalid Course data"),
        ('[{"id": "x"}]', "invalid Course data"),
        ("[]", "no courses"),
    ],
)
def test_bad_snapshot_files(tmp_path: Path, content: str | None, message: str) -> None:
    path = tmp_path / "roster.json"
    if content is not None:
        path.write_text(content)
    with pytest.raises(SnapshotError, match=message) as info:
        load_snapshot(path)
    assert "roster.json" in info.value.message


def test_duplicate_ids_are_rejected(tmp_path: Path) -> None:
    from coursefit_contracts.fixtures import COURSES

    course = COURSES[0].model_dump_json()
    path = tmp_path / "roster.json"
    path.write_text(f"[{course},{course}]")
    with pytest.raises(SnapshotError, match="duplicate"):
        load_snapshot(path)
