"""Initial schema: merchants, payments with their refund totals, processor fees and manual adjustments."""

import sqlite3

STATEMENTS: tuple[str, ...] = (
    """
    CREATE TABLE merchants (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        bank_account TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE payments (
        id TEXT PRIMARY KEY,
        merchant_id TEXT NOT NULL REFERENCES merchants (id),
        currency TEXT NOT NULL,
        amount REAL NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('authorized', 'captured', 'refunded', 'failed')),
        captured_on TEXT,
        refunded_amount REAL NOT NULL DEFAULT 0,
        refunded_on TEXT
    )
    """,
    """
    CREATE TABLE fees (
        payment_id TEXT PRIMARY KEY REFERENCES payments (id),
        amount REAL NOT NULL
    )
    """,
    """
    CREATE TABLE adjustments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        merchant_id TEXT NOT NULL REFERENCES merchants (id),
        currency TEXT NOT NULL,
        day TEXT NOT NULL,
        amount REAL NOT NULL,
        reason TEXT NOT NULL
    )
    """,
    "CREATE INDEX payments_by_capture ON payments (merchant_id, currency, captured_on)",
    "CREATE INDEX payments_by_refund ON payments (merchant_id, currency, refunded_on)",
    "CREATE INDEX adjustments_by_day ON adjustments (merchant_id, currency, day)",
)


def upgrade(connection: sqlite3.Connection) -> None:
    for statement in STATEMENTS:
        connection.execute(statement)
