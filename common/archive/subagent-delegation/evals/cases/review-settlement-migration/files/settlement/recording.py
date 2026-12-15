"""Writes payment events received from the processor webhook into the database."""

import sqlite3
from decimal import Decimal

from settlement.db import transaction
from settlement.fees import processor_fee
from settlement.money import to_minor_units


def record_capture(
    connection: sqlite3.Connection,
    payment_id: str,
    merchant_id: str,
    currency: str,
    amount: Decimal,
    captured_on: str,
) -> None:
    """Store a captured payment together with the fee the processor charges for it."""
    amount_minor: int = to_minor_units(amount, currency)
    fee_minor: int = processor_fee(amount_minor, currency)
    with transaction(connection):
        connection.execute(
            "INSERT INTO payments (id, merchant_id, currency, amount_minor, status, captured_on)"
            " VALUES (?, ?, ?, ?, 'captured', ?)",
            (payment_id, merchant_id, currency, amount_minor, captured_on),
        )
        connection.execute("INSERT INTO fees (payment_id, amount_minor) VALUES (?, ?)", (payment_id, fee_minor))


def record_failure(connection: sqlite3.Connection, payment_id: str, merchant_id: str, currency: str, amount: Decimal) -> None:
    connection.execute(
        "INSERT INTO payments (id, merchant_id, currency, amount_minor, status) VALUES (?, ?, ?, ?, 'failed')",
        (payment_id, merchant_id, currency, to_minor_units(amount, currency)),
    )


def record_refund(connection: sqlite3.Connection, payment_id: str, amount: Decimal, refunded_on: str) -> None:
    """Store one refund. A payment can be refunded in several parts on different days."""
    with transaction(connection):
        currency: str = connection.execute("SELECT currency FROM payments WHERE id = ?", (payment_id,)).fetchone()[0]
        connection.execute(
            "INSERT INTO refunds (payment_id, amount_minor, refunded_on) VALUES (?, ?, ?)",
            (payment_id, to_minor_units(amount, currency), refunded_on),
        )
        connection.execute(
            "UPDATE payments SET status = 'refunded'"
            " WHERE id = ? AND amount_minor <= (SELECT SUM(amount_minor) FROM refunds WHERE payment_id = ?)",
            (payment_id, payment_id),
        )
