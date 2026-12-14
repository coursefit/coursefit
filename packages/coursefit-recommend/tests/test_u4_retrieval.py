from coursefit_contracts.fixtures import ASYNC_ONLY, LECTURE_WITH_LAB
from coursefit_recommend import Bm25Retriever


def test_search_matches_terms_case_insensitively_and_honors_pool() -> None:
    index = Bm25Retriever.build([ASYNC_ONLY, LECTURE_WITH_LAB])
    results = index.search(["PYTHON", "Python"], limit=10)
    assert [item.course_id for item in results] == [LECTURE_WITH_LAB.id]
    assert results[0].score > 0
    assert not index.search(["python"], limit=10, restrict_to={ASYNC_ONLY.id})
    assert not index.search(["python"], limit=0)


def test_wider_search_keeps_stable_prefix() -> None:
    copy = LECTURE_WITH_LAB.model_copy(update={"id": "9999-1"})
    index = Bm25Retriever.build([copy, LECTURE_WITH_LAB])
    all_matches = index.search(["python"], limit=2)
    assert [item.course_id for item in all_matches] == sorted([copy.id, LECTURE_WITH_LAB.id])
    assert index.search(["python"], limit=1) == all_matches[:1]
