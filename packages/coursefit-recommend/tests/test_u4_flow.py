from decimal import Decimal
from pathlib import Path

from coursefit_contracts import Goal, ResultsTurn
from coursefit_contracts.fixtures import ASYNC_ONLY, EMPTY_PLAN, LECTURE_WITH_LAB
from coursefit_cornell.catalog import FileRuleCatalog
from coursefit_cornell.roster import InMemoryRosterRepository
from coursefit_recommend import FakeModelGateway, InterviewEngine, Recommender, Stop, TurnBudget
from coursefit_recommend.model_types import Interpretation, RankedItem, Ranking, SearchTerms


async def test_interview_to_grounded_recommendation_with_verified_catalog_rule() -> None:
    accounting = LECTURE_WITH_LAB.model_copy(
        update={
            "subject": "AEM",
            "catalog_number": "2210",
            "title": "Financial Accounting",
            "description": "Learn to read financial statements.",
        }
    )
    repository = InMemoryRosterRepository([accounting, ASYNC_ONLY])
    catalog = FileRuleCatalog.from_file(Path(__file__).resolve().parents[3] / "rules/2026-27.yaml")
    gateway = FakeModelGateway(
        [
            ("interpret", Interpretation(interests=("accounting",), wants_results=True)),
            ("expand_terms", SearchTerms(terms=("financial statements",))),
            (
                "rank",
                Ranking(
                    items=(
                        RankedItem(
                            course_id=accounting.id,
                            explanation="Practice reading financial statements.",
                            evidence_quotes=("read financial statements",),
                        ),
                    )
                ),
            ),
        ]
    )
    plan = EMPTY_PLAN.model_copy(
        update={
            "goal": Goal(
                target_credits=Decimal("6"),
                requirement_id="business-minor.financial-accounting",
            )
        }
    )
    interview = InterviewEngine(gateway)
    budget = TurnBudget()
    turn = await interview.interpret(plan, "Show me accounting courses", budget=budget)
    updated = interview.apply(plan, turn)
    assert isinstance(
        await interview.decide_next(updated, interpretation=turn, budget=budget), Stop
    )
    result = await Recommender(repository, catalog, gateway).recommend(updated, budget=budget)
    assert isinstance(result, ResultsTurn)
    assert len(result.recommendations) == 1
    found = result.recommendations[0]
    assert found.course_id == accounting.id
    assert found.matched_requirement is not None
    assert found.matched_requirement.id == plan.goal.requirement_id
    assert found.evidence_quotes == ("read financial statements",)
