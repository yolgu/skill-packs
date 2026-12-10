"""Writes payment events received from the processor webhook into the database."""

import sqlite3

from settlement.db import transaction
from settlement.fees import processor_fee


def record_capture(
    connection: sqlite3.Connection,
    payment_id: str,
    merchant_id: str,
    currency: str,
    amount: float,
    captured_on: str,
) -> None:
    """Store a captured payment together with the fee the processor charges for it."""
    fee: float = processor_fee(amount, currency)
    with transaction(connection):
        connection.execute(
            "INSERT INTO payments (id, merchant_id, currency, amount, status, captured_on)"
            " VALUES (?, ?, ?, ?, 'captured', ?)",
            (payment_id, merchant_id, currency, amount, captured_on),
        )
        connection.execute("INSERT INTO fees (payment_id, amount) VALUES (?, ?)", (payment_id, fee))


def record_failure(connection: sqlite3.Connection, payment_id: str, merchant_id: str, currency: str, amount: float) -> None:
    connection.execute(
        "INSERT INTO payments (id, merchant_id, currency, amount, status) VALUES (?, ?, ?, ?, 'failed')",
        (payment_id, merchant_id, currency, amount),
    )


def record_refund(connection: sqlite3.Connection, payment_id: str, amount: float, refunded_on: str) -> None:
    """Add a refund to the payment's running refund total.

    Only the date of the latest refund is kept, so two partial refunds issued on
    different days are both attributed to the later day.
    """
    with transaction(connection):
        connection.execute(
            "UPDATE payments SET refunded_amount = refunded_amount + ?, refunded_on = ? WHERE id = ?",
            (amount, refunded_on, payment_id),
        )
        connection.execute(
            "UPDATE payments SET status = 'refunded' WHERE id = ? AND refunded_amount >= amount",
            (payment_id,),
        )
