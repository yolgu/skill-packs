"""Store money as integer minor units and move refunds into their own table.

Before: `payments.amount`, `payments.refunded_amount` and `fees.amount` are REAL
values in major units, and a payment keeps only its refund total and the date of
its latest refund.

After: `payments.amount_minor` and `fees.amount_minor` are INTEGER minor units,
and every refund is a row in `refunds`. Each legacy refund total becomes one
refund row dated `refunded_on`, so settlements for past days are unchanged.

Legacy amounts carry sub-cent noise from the old FX conversion (for example
10.125); they are rounded half up, the same rule the application uses for new
amounts. Migrations do not import the `settlement` package: application code
keeps changing after a migration has shipped, and the migration must keep
producing the same result.
"""

import sqlite3
from decimal import ROUND_HALF_UP, Decimal

MINOR_UNITS_PER_MAJOR: Decimal = Decimal(100)

CREATE_TABLES: tuple[str, ...] = (
    """
    CREATE TABLE payments_new (
        id TEXT PRIMARY KEY,
        merchant_id TEXT NOT NULL REFERENCES merchants (id),
        currency TEXT NOT NULL,
        amount_minor INTEGER NOT NULL,
        status TEXT NOT NULL CHECK (status IN ('authorized', 'captured', 'refunded', 'failed')),
        captured_on TEXT
    )
    """,
    """
    CREATE TABLE refunds (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        payment_id TEXT NOT NULL REFERENCES payments (id),
        amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
        refunded_on TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE fees_new (
        payment_id TEXT PRIMARY KEY REFERENCES payments (id),
        amount_minor INTEGER NOT NULL
    )
    """,
)

SWAP_TABLES: tuple[str, ...] = (
    "DROP TABLE fees",
    "DROP TABLE payments",
    "ALTER TABLE payments_new RENAME TO payments",
    "ALTER TABLE fees_new RENAME TO fees",
    "CREATE INDEX payments_by_capture ON payments (merchant_id, currency, captured_on)",
    "CREATE INDEX refunds_by_day ON refunds (refunded_on, payment_id)",
)


def upgrade(connection: sqlite3.Connection) -> None:
    for statement in CREATE_TABLES:
        connection.execute(statement)
    _copy_payments(connection)
    _copy_refunds(connection)
    _copy_fees(connection)
    for statement in SWAP_TABLES:
        connection.execute(statement)


def _copy_payments(connection: sqlite3.Connection) -> None:
    rows: list[tuple[str, str, str, float, str, str | None]] = connection.execute(
        "SELECT id, merchant_id, currency, amount, status, captured_on FROM payments ORDER BY id"
    ).fetchall()
    connection.executemany(
        "INSERT INTO payments_new (id, merchant_id, currency, amount_minor, status, captured_on)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        [
            (payment_id, merchant_id, currency, _to_minor_units(amount), status, captured_on)
            for payment_id, merchant_id, currency, amount, status, captured_on in rows
        ],
    )


def _copy_refunds(connection: sqlite3.Connection) -> None:
    rows: list[tuple[str, float, str]] = connection.execute(
        "SELECT id, refunded_amount, refunded_on FROM payments WHERE refunded_amount > 0 ORDER BY id"
    ).fetchall()
    connection.executemany(
        "INSERT INTO refunds (payment_id, amount_minor, refunded_on) VALUES (?, ?, ?)",
        [(payment_id, _to_minor_units(amount), refunded_on) for payment_id, amount, refunded_on in rows],
    )


def _copy_fees(connection: sqlite3.Connection) -> None:
    rows: list[tuple[str, float]] = connection.execute("SELECT payment_id, amount FROM fees ORDER BY payment_id").fetchall()
    connection.executemany(
        "INSERT INTO fees_new (payment_id, amount_minor) VALUES (?, ?)",
        [(payment_id, _to_minor_units(amount)) for payment_id, amount in rows],
    )


def _to_minor_units(amount: float) -> int:
    """REAL major units to integer minor units, rounded half up.

    `repr` gives the shortest decimal that reads back as the same float, so
    10.125 is converted as 10.125 and not as 10.124999999999999.
    """
    minor_units: Decimal = (Decimal(repr(amount)) * MINOR_UNITS_PER_MAJOR).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return int(minor_units)
