"""Manual corrections that operations books against one merchant's payout for one day.

Typical entries are a goodwill credit (positive) or a chargeback fee the
processor billed outside the payment flow (negative). They are entered by hand
from the back-office console and settle on the day they are booked for.
"""

import sqlite3


def record_adjustment(
    connection: sqlite3.Connection,
    merchant_id: str,
    currency: str,
    day: str,
    amount: float,
    reason: str,
) -> None:
    connection.execute(
        "INSERT INTO adjustments (merchant_id, currency, day, amount, reason) VALUES (?, ?, ?, ?, ?)",
        (merchant_id, currency, day, amount, reason),
    )


def adjustments_total(connection: sqlite3.Connection, merchant_id: str, currency: str, day: str) -> float:
    """Sum of the adjustments booked for the merchant, currency and day; credits are positive."""
    total: float = connection.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM adjustments WHERE merchant_id = ? AND currency = ? AND day = ?",
        (merchant_id, currency, day),
    ).fetchone()[0]
    return total
