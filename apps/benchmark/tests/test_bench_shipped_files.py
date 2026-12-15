"""The shipped scenarios and snapshot are valid together (BR-SCN-1 to 5)."""

from bench_support import SHIPPED_SCENARIOS, shipped_courses

from coursefit_bench.checks import check_expected_courses
from coursefit_bench.scenarios import load_scenarios


def test_mvp_scenarios_load_in_order() -> None:
    assert [s.id for s in load_scenarios(SHIPPED_SCENARIOS)] == ["S1", "S2", "S7"]


def test_expected_courses_exist_and_fit() -> None:
    for scenario in load_scenarios(SHIPPED_SCENARIOS):
        check_expected_courses(scenario, shipped_courses())


def test_every_profile_has_a_default_and_the_common_topics() -> None:
    topics = {"interests", "morning", "workload", "credits", "online", "lab", "major"}
    for scenario in load_scenarios(SHIPPED_SCENARIOS):
        keywords = {k for a in scenario.profile.answers for k in a.keywords}
        assert topics <= keywords, scenario.id
        assert scenario.profile.default_answer


def test_s7_expected_course_is_hidden_before_the_correction() -> None:
    from coursefit_schedule import SP27_CALENDAR, blocked_time, feasible_combinations
    from coursefit_schedule.testing.builders import plan_with

    friday_after_noon = plan_with(
        constraints=[{"kind": "blocked_time", "days": ["FR"], "start": "12:00", "end": "23:59"}]
    )
    blocked = blocked_time(friday_after_noon, SP27_CALENDAR)
    info_1720 = [c for c in shipped_courses() if (c.subject, c.catalog_number) == ("INFO", "1720")]
    assert info_1720
    assert all(feasible_combinations(c, blocked).total == 0 for c in info_1720)
