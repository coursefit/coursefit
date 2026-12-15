"""Step 10: the Postgres fixture works for U5 (smoke test)."""

from u5_support import RULES, pg_client, pg_plan, pg_roster

from coursefit_contracts import UpdateGoalInput
from coursefit_contracts.fixtures import LECTURE_WITH_LAB
from coursefit_planning.plan import PlanService
from coursefit_platform.db.database import Database
from coursefit_platform.plans import PostgresPlanRepository


async def test_save_and_load_a_plan_through_postgres(planning_db: Database) -> None:
    client_id = await pg_client(planning_db)
    plans = PostgresPlanRepository(planning_db)
    plan = await pg_plan(plans, client_id, target=12)
    summary = await PlanService(plans, RULES).update_goal(
        client_id,
        UpdateGoalInput(plan_id=plan.id, target_credits=9),  # type: ignore[arg-type]
    )
    assert summary.version == plan.version + 1
    roster = await pg_roster(planning_db, [LECTURE_WITH_LAB])
    assert await roster.get_course("SP27", LECTURE_WITH_LAB.id) == LECTURE_WITH_LAB
