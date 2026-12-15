"""Daily payout per merchant and currency: captured payments minus refunds minus processor fees, plus adjustments."""

import sqlite3
from dataclasses import dataclass

from settlement.adjustments import adjustments_total


@dataclass(frozen=True)
class Payout:
    merchant_id: str
    currency: str
    day: str
    gross_minor: int
    refunds_minor: int
    fees_minor: int
    adjustments_minor: int

    @property
    def net_minor(self) -> int:
        return self.gross_minor - self.refunds_minor - self.fees_minor + self.adjustments_minor


# A refunded payment was still captured: its gross and its fee stay on the day it
# was captured, and the refund is deducted on the day it is issued.
CAPTURED_SQL: str = """
    SELECT COALESCE(SUM(p.amount_minor), 0), COALESCE(SUM(f.amount_minor), 0)
    FROM payments AS p
    LEFT JOIN fees AS f ON f.payment_id = p.id
    WHERE p.merchant_id = ?
      AND p.currency = ?
      AND p.captured_on = ?
      AND p.status IN ('captured', 'refunded')
"""

REFUNDED_SQL: str = """
    SELECT COALESCE(SUM(r.amount_minor), 0)
    FROM refunds AS r
    JOIN payments AS p ON p.id = r.payment_id
    WHERE p.merchant_id = ?
      AND r.refunded_on = ?
"""

ACTIVE_ACCOUNTS_SQL: str = """
    SELECT merchant_id, currency FROM payments WHERE captured_on = ?
    UNION
    SELECT p.merchant_id, p.currency FROM refunds AS r JOIN payments AS p ON p.id = r.payment_id
    WHERE r.refunded_on = ?
    ORDER BY 1, 2
"""


def settle(connection: sqlite3.Connection, merchant_id: str, currency: str, day: str) -> Payout:
    gross_minor: int
    fees_minor: int
    gross_minor, fees_minor = connection.execute(CAPTURED_SQL, (merchant_id, currency, day)).fetchone()
    refunds_minor: int = connection.execute(REFUNDED_SQL, (merchant_id, day)).fetchone()[0]
    adjustments_minor: int = adjustments_total(connection, merchant_id, currency, day)
    return Payout(
        merchant_id=merchant_id,
        currency=currency,
        day=day,
        gross_minor=gross_minor,
        refunds_minor=refunds_minor,
        fees_minor=fees_minor,
        adjustments_minor=adjustments_minor,
    )


def settle_day(connection: sqlite3.Connection, day: str) -> list[Payout]:
    """One payout for every merchant and currency with a capture or a refund on `day`."""
    accounts: list[tuple[str, str]] = connection.execute(ACTIVE_ACCOUNTS_SQL, (day, day)).fetchall()
    payouts: list[Payout] = [settle(connection, merchant_id, currency, day) for merchant_id, currency in accounts]
    return payouts
