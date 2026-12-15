"""Daily payout per merchant and currency: captured payments minus refunds minus processor fees, plus adjustments."""

import sqlite3
from dataclasses import dataclass

from settlement.adjustments import adjustments_total
from settlement.currency import minor_unit_digits


@dataclass(frozen=True)
class Payout:
    merchant_id: str
    currency: str
    day: str
    gross: float
    refunds: float
    fees: float
    adjustments: float

    @property
    def net(self) -> float:
        return round(self.gross - self.refunds - self.fees + self.adjustments, minor_unit_digits(self.currency))


# A refunded payment was still captured: its gross and its fee stay on the day it
# was captured, and the refund is deducted on the day it is issued.
CAPTURED_SQL: str = """
    SELECT COALESCE(SUM(p.amount), 0), COALESCE(SUM(f.amount), 0)
    FROM payments AS p
    LEFT JOIN fees AS f ON f.payment_id = p.id
    WHERE p.merchant_id = ?
      AND p.currency = ?
      AND p.captured_on = ?
      AND p.status IN ('captured', 'refunded')
"""

REFUNDED_SQL: str = """
    SELECT COALESCE(SUM(p.refunded_amount), 0)
    FROM payments AS p
    WHERE p.merchant_id = ?
      AND p.currency = ?
      AND p.refunded_on = ?
"""

ACTIVE_ACCOUNTS_SQL: str = """
    SELECT merchant_id, currency FROM payments WHERE captured_on = ? OR refunded_on = ?
    GROUP BY merchant_id, currency
    ORDER BY merchant_id, currency
"""


def settle(connection: sqlite3.Connection, merchant_id: str, currency: str, day: str) -> Payout:
    gross: float
    fees: float
    gross, fees = connection.execute(CAPTURED_SQL, (merchant_id, currency, day)).fetchone()
    refunds: float = connection.execute(REFUNDED_SQL, (merchant_id, currency, day)).fetchone()[0]
    adjustments: float = adjustments_total(connection, merchant_id, currency, day)
    return Payout(
        merchant_id=merchant_id,
        currency=currency,
        day=day,
        gross=gross,
        refunds=refunds,
        fees=fees,
        adjustments=adjustments,
    )


def settle_day(connection: sqlite3.Connection, day: str) -> list[Payout]:
    """One payout for every merchant and currency with a capture or a refund on `day`."""
    accounts: list[tuple[str, str]] = connection.execute(ACTIVE_ACCOUNTS_SQL, (day, day)).fetchall()
    payouts: list[Payout] = [settle(connection, merchant_id, currency, day) for merchant_id, currency in accounts]
    return payouts
