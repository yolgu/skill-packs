"""Splits a model's reported cost between the main conversation and subagents that ran on the same model.

The harness reports cost per model, not per agent. When subagents share the main
conversation's model, the main conversation's part is its own tokens priced at the
model's list price, and the subagents' part is the rest of the reported cost. The
reported cost stays the source of truth: a split is made only when the list price
reproduces the model's reported cost from its token totals.

The list prices were derived from the harness's own reported costs (Claude Code 2.1.335,
runs of 2026-12-09 and 2026-12-10), not taken from a published table. For
claude-opus-5-5 the five prices below reproduce every per-model cost report of those
runs with no error beyond float rounding.
"""

from dataclasses import dataclass
from enum import StrEnum

from delegation_eval.transcript import ModelSpend, TokenCounts, is_same_model

TOKENS_PER_PRICE_UNIT: int = 1_000_000
# Relative to the reported cost; the derived prices reproduce every stored run to float rounding.
RECONSTRUCTION_TOLERANCE: float = 1e-6


class UnsplitCause(StrEnum):
    """Why the subagents' part of a run's cost is unknown."""

    SUBAGENT_MODEL_NOT_OBSERVED = "subagent_model_not_observed"
    TOKENS_NOT_RECORDED = "tokens_not_recorded"
    MAIN_CONVERSATION_TOKENS_UNKNOWN = "main_conversation_tokens_unknown"
    NO_LIST_PRICE = "no_list_price"
    COST_NOT_REPRODUCED = "cost_not_reproduced"


@dataclass(frozen=True)
class ListPrice:
    """Dollars per million tokens of each billed kind."""

    input: float
    output: float
    cache_read: float
    cache_write_5m: float
    cache_write_1h: float

    def cost_usd(self, tokens: TokenCounts) -> float:
        return (
            tokens.input_tokens * self.input
            + tokens.output_tokens * self.output
            + tokens.cache_read_tokens * self.cache_read
            + tokens.cache_write_5m_tokens * self.cache_write_5m
            + tokens.cache_write_1h_tokens * self.cache_write_1h
        ) / TOKENS_PER_PRICE_UNIT

    def reproduces(self, tokens: TokenCounts, reported_cost_usd: float) -> bool:
        return abs(self.cost_usd(tokens) - reported_cost_usd) <= RECONSTRUCTION_TOLERANCE * reported_cost_usd


LIST_PRICES: dict[str, ListPrice] = {
    "claude-opus-5-5": ListPrice(input=4.0, output=20.0, cache_read=0.2, cache_write_5m=5.0, cache_write_1h=8.0),
}


def subagent_share_usd(spend: ModelSpend) -> float | UnsplitCause:
    """The part of one model's reported cost that subagents spent, the main conversation having used it too."""
    if spend.tokens is None:
        return UnsplitCause.TOKENS_NOT_RECORDED
    if spend.main_conversation_tokens is None:
        return UnsplitCause.MAIN_CONVERSATION_TOKENS_UNKNOWN
    price: ListPrice | None = _list_price_of(spend.model)
    if price is None:
        return UnsplitCause.NO_LIST_PRICE
    if not price.reproduces(spend.tokens, spend.cost_usd):
        return UnsplitCause.COST_NOT_REPRODUCED
    return spend.cost_usd - price.cost_usd(spend.main_conversation_tokens)


def _list_price_of(model: str) -> ListPrice | None:
    return next((price for name, price in LIST_PRICES.items() if is_same_model(model, name)), None)
