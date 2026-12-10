"""Model prices, used to estimate the cost of each model call.

Prices are USD per million tokens on the Anthropic API, as published on
2026-11-03. Update this table when prices change; the provider's invoice is
the source of truth, and costs recorded here are estimates.
"""
from dataclasses import dataclass
from decimal import Decimal

MILLION = Decimal(1_000_000)
CACHE_WRITE_5M = Decimal("1.25")  # multiple of the input price
CACHE_WRITE_1H = Decimal("2")


@dataclass(frozen=True)
class Price:
    input: Decimal
    output: Decimal
    cache_read: Decimal


@dataclass(frozen=True)
class Usage:
    """Token counts for one model call."""

    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0

    @property
    def cache_write_tokens(self) -> int:
        return self.cache_write_5m_tokens + self.cache_write_1h_tokens

    @property
    def prompt_tokens(self) -> int:
        return self.input_tokens + self.cache_read_tokens + self.cache_write_tokens

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.output_tokens


def _price(input_: str, output: str, cache_read: str) -> Price:
    return Price(Decimal(input_), Decimal(output), Decimal(cache_read))


PRICES: dict[str, Price] = {
    "claude-fable-5-2": _price("8.00", "40.00", "0.20"),
    "claude-opus-5-5": _price("4.00", "20.00", "0.20"),
    "claude-sonnet-5-5": _price("2.00", "10.00", "0.10"),
    "claude-haiku-5-5": _price("0.10", "0.50", "0.01"),
}

# Claude Haiku 5.5 costs more when the prompt is over 100K tokens.
HAIKU_LONG_PROMPT_TOKENS = 100_000
HAIKU_LONG_PROMPT_PRICE = _price("0.50", "2.50", "0.05")


def is_known_model(model: str) -> bool:
    return model in PRICES


def cost_usd(model: str, usage: Usage) -> Decimal:
    """Estimated cost of one call. Raises KeyError for a model outside the table."""
    price = PRICES[model]
    if model == "claude-haiku-5-5" and usage.prompt_tokens > HAIKU_LONG_PROMPT_TOKENS:
        price = HAIKU_LONG_PROMPT_PRICE
    total = (
        usage.input_tokens * price.input
        + usage.output_tokens * price.output
        + usage.cache_read_tokens * price.cache_read
        + usage.cache_write_5m_tokens * price.input * CACHE_WRITE_5M
        + usage.cache_write_1h_tokens * price.input * CACHE_WRITE_1H
    )
    return (total / MILLION).quantize(Decimal("0.000001"))
