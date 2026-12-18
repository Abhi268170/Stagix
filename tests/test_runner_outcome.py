from decimal import Decimal

from stagix.models import TaskStatus
from stagix.orchestrator.runner import decide_outcome

LIMITS = {"tokens_used": 10, "max_tokens": 100}


def test_success():
    assert decide_outcome({"outcome": "success"}, timed_out=False, **LIMITS).status == TaskStatus.SUCCEEDED


def test_time_limit():
    outcome = decide_outcome(None, timed_out=True, **LIMITS)

    assert (outcome.status, outcome.error) == (TaskStatus.LIMIT_EXCEEDED, "Stopped at the time limit.")


def test_token_budget_wins_over_the_agent_error_it_caused():
    result = {"outcome": "error_during_execution", "error": "API error 403"}

    outcome = decide_outcome(result, timed_out=False, tokens_used=100, max_tokens=100)

    assert (outcome.status, outcome.error) == (TaskStatus.LIMIT_EXCEEDED, "Stopped at the token budget.")


def test_turn_limit():
    outcome = decide_outcome({"outcome": "error_max_turns"}, timed_out=False, **LIMITS)

    assert (outcome.status, outcome.error) == (TaskStatus.LIMIT_EXCEEDED, "Stopped at the turn limit.")


def test_agent_error_and_missing_result_are_failures():
    assert decide_outcome({"outcome": "error", "error": "boom"}, timed_out=False, **LIMITS).error == "boom"
    assert decide_outcome(None, timed_out=False, **LIMITS).status == TaskStatus.FAILED


def test_spending_limit_wins_over_the_agent_error_it_caused():
    result = {"outcome": "error_during_execution", "error": "API error 403"}

    outcome = decide_outcome(result, timed_out=False, cost_used=Decimal("2.01"), max_cost=Decimal("2"), **LIMITS)

    assert (outcome.status, outcome.error) == (TaskStatus.LIMIT_EXCEEDED, "Stopped at its spending limit.")


def test_no_spending_limit_for_tasks_from_before_projects():
    outcome = decide_outcome({"outcome": "success"}, timed_out=False, cost_used=Decimal("99"), max_cost=None, **LIMITS)

    assert outcome.status == TaskStatus.SUCCEEDED
