"""Currencies the back office settles and the size of their minor unit.

The digit counts follow ISO 4217: a currency with 2 digits is paid out in
hundredths (cents), a currency with 0 digits has no minor unit at all.
"""

MINOR_UNIT_DIGITS: dict[str, int] = {
    "USD": 2,
    "EUR": 2,
    "GBP": 2,
    "JPY": 0,
    "KRW": 0,
}


class UnsupportedCurrency(ValueError):
    """A currency the processor contract does not cover."""


def minor_unit_digits(currency: str) -> int:
    try:
        digits: int = MINOR_UNIT_DIGITS[currency]
    except KeyError as error:
        raise UnsupportedCurrency(currency) from error
    return digits
