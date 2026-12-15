"""ScriptedResponder examples (BR-RESP-1 to 4). The property P-U8-1 is in test_bench_properties."""

import pytest

from coursefit_bench.responder import DEFAULT_MATCH, ScriptedResponder
from coursefit_bench.scenarios import ScriptedAnswer, StudentProfile

PROFILE = StudentProfile(
    answers=(
        ScriptedAnswer(keywords=("time of day", "morning"), answer="Afternoons, please."),
        ScriptedAnswer(keywords=("time",), answer="Any time works."),
        ScriptedAnswer(keywords=("workload", "hours"), answer="Moderate."),
        ScriptedAnswer(keywords=("in person", "online"), answer="In person."),
    ),
    default_answer="No strong preference.",
)
responder = ScriptedResponder()


@pytest.mark.parametrize(
    ("question", "matched", "text"),
    [
        ("What TIME OF DAY do you prefer?", "time of day", "Afternoons, please."),
        ("Do you like morning classes?", "morning", "Afternoons, please."),
        ("Any time constraints?", "time", "Any time works."),
        ("How many hours a week can you study?", "hours", "Moderate."),
        ("In\nperson or remote?", "in person", "In person."),
        ("Do you prefer online?", "online", "In person."),
    ],
)
def test_matches(question: str, matched: str, text: str) -> None:
    answer = responder.answer(PROFILE, question)
    assert (answer.matched, answer.text) == (matched, text)


@pytest.mark.parametrize(
    "question",
    ["Do you sometimes skip class?", "Is a timetable useful?", "Prefer mornings-only?x", ""],
)
def test_partial_words_do_not_match(question: str) -> None:
    # "sometimes", "timetable" and "mornings" contain keywords but aren't whole-word matches.
    answer = responder.answer(PROFILE, question)
    assert answer.matched == DEFAULT_MATCH
    assert answer.text == "No strong preference."


def test_first_entry_wins_when_two_topics_match() -> None:
    # "morning" (entry 1) and "workload" (entry 3) both appear; file order wins.
    answer = responder.answer(PROFILE, "Is your workload lighter in the morning?")
    assert answer.matched == "morning"


def test_regex_characters_in_keywords_are_literal() -> None:
    profile = StudentProfile(
        answers=(ScriptedAnswer(keywords=("c++",), answer="Yes."),), default_answer="No."
    )
    assert responder.answer(profile, "Do you know C++ ?").matched == "c++"
    assert responder.answer(profile, "Do you know cpp?").matched == DEFAULT_MATCH
