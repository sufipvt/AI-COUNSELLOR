# tests for the boxes that don't need the llm.  run with:  pytest

from app.state import CounsellorState
from app.nodes import clean_question, fact_check


def test_clean_question_removes_spaces():
    state = CounsellorState(question="   What is MBBS?   ")
    result = clean_question(state)
    assert result.question == "What is MBBS?"


def test_fact_check_passes_when_numbers_are_in_facts():
    state = CounsellorState(
        facts="total_fee_lakh: 30, duration_years: 6",
        answer="The fee is 30 lakh for 6 years.",
    )
    result = fact_check(state)
    assert result.check_passed is True


def test_fact_check_fails_on_made_up_number():
    state = CounsellorState(
        facts="total_fee_lakh: 30",
        answer="The fee is 45 lakh.",
    )
    result = fact_check(state)
    assert result.check_passed is False
