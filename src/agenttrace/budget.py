"""A per-run limit on tokens and money, checked before every model call."""

from collections.abc import Sequence
from typing import Literal

from agenttrace.llm import Message, Usage

# Rough and deliberately high: about three characters a token.
CHARS_PER_TOKEN = 3


def estimate_tokens(messages: Sequence[Message]) -> int:
    return sum(len(m.content) // CHARS_PER_TOKEN + 8 for m in messages)


class BudgetExceeded(Exception):
    """The next model call could pass the limit, so it was not made."""

    def __init__(self, reason: Literal["token_budget", "cost_budget"], detail: str) -> None:
        super().__init__(detail)
        self.reason = reason


class Budget:
    """Counts what was used and refuses a call that might go over.

    Money can only be checked when the provider reports a cost. The size of a reply is not
    known in advance, so a run can end over the token limit by at most one reply longer than
    `reply_tokens`.
    """

    def __init__(
        self,
        max_tokens: int,
        max_inr: float | None = None,
        inr_per_usd: float = 95.56,
        reply_tokens: int = 1500,
    ) -> None:
        if max_tokens <= 0 or (max_inr is not None and max_inr <= 0):
            raise ValueError("budget limits must be positive")
        self.max_tokens = max_tokens
        self.max_inr = max_inr
        self.inr_per_usd = inr_per_usd
        self.reply_tokens = reply_tokens
        self.usage = Usage(input_tokens=0, output_tokens=0)
        self._last_inr = 0.0

    @property
    def spent_tokens(self) -> int:
        return self.usage.input_tokens + self.usage.output_tokens

    @property
    def spent_inr(self) -> float:
        return (self.usage.cost_usd or 0.0) * self.inr_per_usd

    def check(self, messages: Sequence[Message], reserve: int = 0) -> None:
        """Raise unless this call, and `reserve` tokens after it, fit."""
        needed = estimate_tokens(messages) + self.reply_tokens + reserve
        if self.spent_tokens + needed > self.max_tokens:
            raise BudgetExceeded(
                "token_budget",
                f"{self.spent_tokens} of {self.max_tokens} tokens used; "
                f"the next call may need {needed}",
            )
        # The last call is the best available guess for the price of the next one.
        if self.max_inr is not None and self.spent_inr + self._last_inr > self.max_inr:
            raise BudgetExceeded(
                "cost_budget", f"₹{self.spent_inr:.2f} of ₹{self.max_inr:.2f} used"
            )

    def add(self, usage: Usage) -> None:
        cost = self.usage.cost_usd
        if usage.cost_usd is not None:
            cost = (cost or 0.0) + usage.cost_usd
        self._last_inr = (usage.cost_usd or 0.0) * self.inr_per_usd
        self.usage = Usage(
            input_tokens=self.usage.input_tokens + usage.input_tokens,
            output_tokens=self.usage.output_tokens + usage.output_tokens,
            cost_usd=cost,
        )
