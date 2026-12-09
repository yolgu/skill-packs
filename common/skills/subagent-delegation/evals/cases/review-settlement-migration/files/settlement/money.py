"""Amounts are stored and computed as integers in the currency's minor unit.

Decimal amounts in major units (as the processor webhook sends them) are
converted once, on the way in, and formatted back only for the bank file.
"""

from decimal import ROUND_HALF_UP, Decimal

from settlement.currency import minor_unit_digits


def to_minor_units(amount: Decimal, currency: str) -> int:
    """Round half up to the currency's minor unit: 10.125 USD is 1013 cents."""
    scale: Decimal = Decimal(10) ** minor_unit_digits(currency)
    minor_units: Decimal = (amount * scale).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(minor_units)


def format_minor_units(amount_minor: int, currency: str) -> str:
    digits: int = minor_unit_digits(currency)
    major: Decimal = Decimal(amount_minor).scaleb(-digits)
    return f"{major:.{digits}f}"
