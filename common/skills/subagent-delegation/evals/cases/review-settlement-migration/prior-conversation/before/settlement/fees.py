"""Processor fees charged on each captured payment. See docs/fees.md."""

from dataclasses import dataclass

from settlement.currency import minor_unit_digits


@dataclass(frozen=True)
class FeeSchedule:
    percent_bps: int
    fixed: float


FEE_SCHEDULES: dict[str, FeeSchedule] = {
    "USD": FeeSchedule(percent_bps=290, fixed=0.30),
    "EUR": FeeSchedule(percent_bps=250, fixed=0.25),
    "GBP": FeeSchedule(percent_bps=250, fixed=0.20),
    "JPY": FeeSchedule(percent_bps=360, fixed=0.0),
    "KRW": FeeSchedule(percent_bps=330, fixed=0.0),
}


def processor_fee(amount: float, currency: str) -> float:
    """Fee for one captured payment, rounded the way the processor rounds it."""
    schedule: FeeSchedule = FEE_SCHEDULES[currency]
    percentage_part: float = round(amount * schedule.percent_bps / 10_000, minor_unit_digits(currency))
    return percentage_part + schedule.fixed
