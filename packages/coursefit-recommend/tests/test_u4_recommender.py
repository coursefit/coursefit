from decimal import Decimal

import pytest

from coursefit_contracts import ConflictTurn, Preferences, ResultsTurn, Selection
from coursefit_contracts.fixtures import ASYNC_ONLY, EMPTY_PLAN, LECTURE_WITH_LAB, TBA_SECTION
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_recommend import FakeModelGateway, ModelUnavailable, Recommender, TurnBudget
from coursefit_recommend.model_types import RankedItem, Ranking, RankingPrompt, SearchTerms
from coursefit_schedule import enumerate_combinations


def ranking_item(course_id: str, quote: str) -> RankedItem:
    return RankedItem(
        course_id=course_id, explanation="Matches your interests.", evidence_quotes=(quote,)
    )


async def test_filters_unsupported_evidence_and_returns_shortlist_note() -> None:
    ranked = Ranking(
        items=(
            ranking_item(ASYNC_ONLY.id, "bad evidence"),
            ranking_item(LECTURE_WITH_LAB.id, "data analysis in Python"),
            ranking_item("999-1", "fake"),
        )
    )
    fake = FakeModelGateway([("rank", ranked)])
    rec = Recommender(
        InMemoryRosterRepository([ASYNC_ONLY, LECTURE_WITH_LAB, TBA_SECTION]),
        FileRuleCatalog.from_rules([]),
        fake,
    )
    result = await rec.recommend(EMPTY_PLAN, budget=TurnBudget())
    assert isinstance(result, ResultsTurn)
    assert [item.course_id for item in result.recommendations] == [LECTURE_WITH_LAB.id]
    assert result.interpretation_notes
    prompt = fake.calls[0][1]
    assert isinstance(prompt, RankingPrompt)
    assert TBA_SECTION.id not in {candidate.course_id for candidate in prompt.courses}
    options = await rec.section_options(EMPTY_PLAN, LECTURE_WITH_LAB.id)
    assert options.total == result.recommendations[0].other_feasible_count + 1


async def test_no_matches_is_distinct_from_feasibility_conflict() -> None:
    fake = FakeModelGateway([("expand_terms", SearchTerms(terms=("accordion",)))])
    rec = Recommender(InMemoryRosterRepository([TBA_SECTION]), FileRuleCatalog.from_rules([]), fake)
    with_interests = EMPTY_PLAN.model_copy(
        update={"preferences": Preferences(interests=("accordion",))}
    )
    no_matches = await rec.recommend(with_interests, budget=TurnBudget())
    assert isinstance(no_matches, ResultsTurn) and not no_matches.recommendations
    assert isinstance(await rec.recommend(EMPTY_PLAN, budget=TurnBudget()), ConflictTurn)
    assert [task for task, _ in fake.calls] == ["expand_terms"]


async def test_all_unsupported_items_use_model_error() -> None:
    fake = FakeModelGateway([("rank", Ranking(items=(ranking_item(ASYNC_ONLY.id, "fake"),)))])
    rec = Recommender(InMemoryRosterRepository([ASYNC_ONLY]), FileRuleCatalog.from_rules([]), fake)
    with pytest.raises(ModelUnavailable):
        await rec.recommend(EMPTY_PLAN, budget=TurnBudget())


async def test_caps_feasible_ranking_pool_after_widening() -> None:
    blocked = [
        TBA_SECTION.model_copy(update={"id": f"{1000+i}-1", "description": "visual systems " * 10})
        for i in range(25)
    ]
    fits = [
        ASYNC_ONLY.model_copy(update={"id": f"{2000+i}-1", "description": "visual systems"})
        for i in range(25)
    ]
    fake = FakeModelGateway(
        [
            ("expand_terms", SearchTerms(terms=("visual systems",))),
            ("rank", Ranking(items=(ranking_item(fits[0].id, "visual systems"),))),
        ]
    )
    rec = Recommender(
        InMemoryRosterRepository([*blocked, *fits]), FileRuleCatalog.from_rules([]), fake
    )
    plan = EMPTY_PLAN.model_copy(update={"preferences": Preferences(interests=("visual",))})
    await rec.recommend(plan, budget=TurnBudget())
    prompt = fake.calls[-1][1]
    assert isinstance(prompt, RankingPrompt)
    assert len(prompt.courses) == 20
    assert {candidate.course_id for candidate in prompt.courses} <= {course.id for course in fits}


async def test_selected_course_stays_available_only_for_section_switching() -> None:
    combo = next(enumerate_combinations(ASYNC_ONLY))
    plan = EMPTY_PLAN.model_copy(
        update={
            "selections": (
                Selection(course_id=ASYNC_ONLY.id, combination=combo, credits=Decimal(3)),
            )
        }
    )
    fake = FakeModelGateway()
    rec = Recommender(InMemoryRosterRepository([ASYNC_ONLY]), FileRuleCatalog.from_rules([]), fake)
    conflict = await rec.recommend(plan, budget=TurnBudget())
    assert isinstance(conflict, ConflictTurn)
    assert conflict.blocking_constraints[0].source == "selections"
    assert (await rec.section_options(plan, ASYNC_ONLY.id)).total == 1
    assert not fake.calls
