"""Processor fees charged on each captured payment. See docs/fees.md."""

from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, Decimal


@dataclass(frozen=True)
class FeeSchedule:
    percent_bps: int
    fixed_minor: int


FEE_SCHEDULES: dict[str, FeeSchedule] = {
    "USD": FeeSchedule(percent_bps=290, fixed_minor=30),
    "EUR": FeeSchedule(percent_bps=250, fixed_minor=25),
    "GBP": FeeSchedule(percent_bps=250, fixed_minor=20),
    "JPY": FeeSchedule(percent_bps=360, fixed_minor=0),
    "KRW": FeeSchedule(percent_bps=330, fixed_minor=0),
}

BASIS_POINTS: Decimal = Decimal(10_000)


def processor_fee(amount_minor: int, currency: str) -> int:
    """Fee in minor units for one captured payment, rounded the way the processor rounds it."""
    schedule: FeeSchedule = FEE_SCHEDULES[currency]
    percentage_part: Decimal = Decimal(amount_minor) * schedule.percent_bps / BASIS_POINTS
    rounded_part: int = int(percentage_part.quantize(Decimal(1), rounding=ROUND_HALF_EVEN))
    return rounded_part + schedule.fixed_minor
