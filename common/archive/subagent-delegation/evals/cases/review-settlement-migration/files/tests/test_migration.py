import sqlite3
import unittest

from settlement import db, migrate
from settlement.payouts import Payout, settle

LEGACY_PAYMENTS: list[tuple[str, str, str, float, str, str | None, float, str | None]] = [
    ("p-1", "m-100", "USD", 40.00, "captured", "2024-02-28", 0.0, None),
    ("p-2", "m-100", "USD", 10.125, "captured", "2024-02-28", 4.00, "2024-02-29"),
    ("p-3", "m-100", "USD", 20.00, "refunded", "2024-02-28", 20.00, "2024-02-29"),
    ("p-4", "m-200", "EUR", 19.99, "captured", "2024-02-28", 0.0, None),
    ("p-5", "m-200", "EUR", 5.00, "failed", None, 0.0, None),
]
LEGACY_FEES: list[tuple[str, float]] = [("p-1", 1.46), ("p-2", 0.59), ("p-3", 0.88), ("p-4", 0.75)]


def open_legacy_database() -> sqlite3.Connection:
    """A database at the schema production runs today, holding representative rows."""
    connection: sqlite3.Connection = db.connect(":memory:")
    migrate.apply(connection, migrate.discover()[0])
    connection.executemany(
        "INSERT INTO merchants (id, name, bank_account) VALUES (?, ?, ?)",
        [("m-100", "Corner Bakery", "ACCT-0100"), ("m-200", "Harbor Books", "ACCT-0200")],
    )
    connection.executemany(
        "INSERT INTO payments (id, merchant_id, currency, amount, status, captured_on, refunded_amount, refunded_on)"
        " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        LEGACY_PAYMENTS,
    )
    connection.executemany("INSERT INTO fees (payment_id, amount) VALUES (?, ?)", LEGACY_FEES)
    return connection


class MinorUnitsMigrationTest(unittest.TestCase):
    def setUp(self) -> None:
        self.connection: sqlite3.Connection = open_legacy_database()
        self.addCleanup(self.connection.close)
        self.applied: list[int] = migrate.apply_pending(self.connection)

    def test_applies_once(self) -> None:
        self.assertEqual(self.applied, [2])
        self.assertEqual(migrate.apply_pending(self.connection), [])

    def test_amounts_become_minor_units_rounded_half_up(self) -> None:
        amounts: dict[str, int] = dict(self.connection.execute("SELECT id, amount_minor FROM payments").fetchall())
        self.assertEqual(amounts, {"p-1": 4000, "p-2": 1013, "p-3": 2000, "p-4": 1999, "p-5": 500})

    def test_refund_totals_become_refund_rows(self) -> None:
        refunds: list[tuple[str, int, str]] = self.connection.execute(
            "SELECT payment_id, amount_minor, refunded_on FROM refunds ORDER BY payment_id"
        ).fetchall()
        self.assertEqual(refunds, [("p-2", 400, "2024-02-29"), ("p-3", 2000, "2024-02-29")])

    def test_settlements_for_past_days_are_unchanged(self) -> None:
        capture_day: Payout = settle(self.connection, "m-100", "USD", "2024-02-28")
        refund_day: Payout = settle(self.connection, "m-100", "USD", "2024-02-29")
        euro_day: Payout = settle(self.connection, "m-200", "EUR", "2024-02-28")
        self.assertEqual(capture_day.net_minor, 4000 + 1013 + 2000 - 146 - 59 - 88)
        self.assertEqual(refund_day.net_minor, -2400)
        self.assertEqual(euro_day.net_minor, 1999 - 75)


if __name__ == "__main__":
    unittest.main()
