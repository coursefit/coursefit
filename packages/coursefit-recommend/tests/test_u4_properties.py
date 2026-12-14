from hypothesis import given
from hypothesis import strategies as st

from coursefit_contracts import Plan
from coursefit_contracts.fixtures import EMPTY_PLAN
from coursefit_contracts.testing.strategies import plans
from coursefit_recommend import FakeModelGateway, InterpretedTurn, InterviewEngine
from coursefit_recommend.model_types import CandidateEvidence, Interpretation, RankedItem, Ranking
from coursefit_recommend.recommender import validate_ranked

_WORD = st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=10)


@given(st.lists(st.tuples(st.integers(1, 12), _WORD), max_size=20))
def test_ranking_round_trip_and_grounding(entries: list[tuple[int, str]]) -> None:
    evidence = tuple(
        CandidateEvidence(course_id=f"{i}-1", description=f"Study course {i}") for i in range(1, 8)
    )
    ranking = Ranking(
        items=tuple(
            RankedItem(
                course_id=f"{i}-1",
                explanation="Description evidence.",
                evidence_quotes=(f"course {i}" if i % 2 else word,),
            )
            for i, word in entries
        )
    )
    assert Ranking.model_validate_json(ranking.model_dump_json()) == ranking
    accepted = validate_ranked(ranking.items, evidence)
    ids = [item.course_id for item in accepted]
    assert len(ids) == len(set(ids))
    descriptions = {candidate.course_id: candidate.description for candidate in evidence}
    assert all(
        quote in descriptions[item.course_id] for item in accepted for quote in item.evidence_quotes
    )


@given(plans(), st.lists(_WORD, max_size=20))
def test_preference_update_preserves_plan_constraints_and_identity(
    plan: Plan, interests: list[str]
) -> None:
    engine = InterviewEngine(FakeModelGateway())
    turn = InterpretedTurn(Interpretation(interests=tuple(interests)), "Update my interests")
    updated = engine.apply(plan, turn)
    assert updated.constraints == plan.constraints
    assert updated.busy == plan.busy
    assert updated.id == plan.id and updated.client_id == plan.client_id
    assert updated.selections == plan.selections
    assert Plan.model_validate_json(updated.model_dump_json()) == updated
    assert not EMPTY_PLAN.constraints
