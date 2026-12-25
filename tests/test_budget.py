import pytest

from agenttrace.budget import Budget, BudgetExceeded
from agenttrace.llm import Message, Usage

SHORT = [Message(role="user", content="x" * 30)]  # 18 estimated tokens


def test_counts_usage_and_refuses_the_call_that_may_not_fit() -> None:
    budget = Budget(max_tokens=200, reply_tokens=50)
    budget.check(SHORT)
    budget.add(Usage(input_tokens=100, output_tokens=40))

    with pytest.raises(BudgetExceeded) as caught:
        budget.check(SHORT)

    assert caught.value.reason == "token_budget"
    assert budget.spent_tokens == 140


def test_reserve_is_kept_for_the_final_answer() -> None:
    budget = Budget(max_tokens=100, reply_tokens=50)
    budget.check(SHORT)

    with pytest.raises(BudgetExceeded):
        budget.check(SHORT, reserve=40)


def test_stops_when_the_next_call_would_pass_the_money_limit() -> None:
    budget = Budget(max_tokens=10_000, max_inr=3.0, inr_per_usd=100.0, reply_tokens=1)
    budget.add(Usage(input_tokens=1, output_tokens=1, cost_usd=0.01))
    budget.check(SHORT)
    budget.add(Usage(input_tokens=1, output_tokens=1, cost_usd=0.015))

    with pytest.raises(BudgetExceeded) as caught:
        budget.check(SHORT)

    assert caught.value.reason == "cost_budget"
    assert budget.spent_inr == pytest.approx(2.5)


@pytest.mark.parametrize(("tokens", "inr"), [(0, None), (10, 0.0)])
def test_rejects_limits_that_are_not_positive(tokens: int, inr: float | None) -> None:
    with pytest.raises(ValueError, match="positive"):
        Budget(tokens, inr)
