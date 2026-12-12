"""The fixtures import, validate, and cover the cases other units rely on (Q13)."""

from decimal import Decimal

from coursefit_contracts import fixtures as f


def test_fixture_sets() -> None:
    assert len(f.COURSES) == len(f.COURSES_BY_ID) == 13
    assert len(f.PLANS) == 3
    assert len({p.id for p in f.PLANS}) == 3


def test_fixture_cases_are_present() -> None:
    lab_group = f.LECTURE_WITH_LAB.groups[0]
    assert lab_group.required_components == ("LEC", "LAB")
    assert f.VARIABLE_CREDIT.groups[0].credits_max > f.VARIABLE_CREDIT.groups[0].credits_min
    assert f.HALF_CREDIT.groups[0].credits_min == Decimal("1.5")
    assert f.QUARTER_CREDIT.groups[0].credits_min == Decimal("0.25")
    assert f.ASYNC_ONLY.groups[0].sections[0].is_async
    assert f.PARTIAL_TERM.groups[0].session_code == "7W1"
    assert f.CROSS_LISTED_INFO.id != f.CROSS_LISTED_CS.id
    assert f.CROSS_LISTED_CS.key in f.CROSS_LISTED_INFO.cross_listings
    assert f.TBA_SECTION.groups[0].sections[0].meetings[0].time_tba
    assert len(f.MULTI_GROUP.groups) == 2
    assert f.EMPTY_PLAN.busy.weekly == () and f.EMPTY_PLAN.busy.dated == ()
    assert len(f.PLAN_WITH_SELECTION.selections) == 1


def test_back_to_back_and_overlap_times() -> None:
    a = f.BACK_TO_BACK_A.groups[0].sections[0].meetings[0]
    b = f.BACK_TO_BACK_B.groups[0].sections[0].meetings[0]
    c = f.ONE_MINUTE_OVERLAP.groups[0].sections[0].meetings[0]
    assert a.end_time == b.start_time
    assert b.end_time is not None and c.start_time is not None
    assert c.start_time < b.end_time


def test_selection_combination_is_valid_for_its_course() -> None:
    selection = f.PLAN_WITH_SELECTION.selections[0]
    f.COURSES_BY_ID[selection.course_id].check_combination(selection.combination)
