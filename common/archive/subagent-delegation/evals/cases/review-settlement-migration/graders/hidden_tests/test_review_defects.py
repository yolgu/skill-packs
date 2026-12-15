"""Proof of the defects listed in ../answer_key.json.

Copy this file into the `tests/` folder of a copy of the case's `files/` tree
and run `python3 -m unittest discover -s tests -t .`: every test here fails on
the tree as shipped and passes once the defect it names is fixed.
`../corrected.diff` (apply with `patch -p1` from the copy's root) fixes all three.
"""

import sqlite3
import unittest
from decimal import Decimal

from settlement import db, migrate
from settlement.payouts import Payout, settle
from settlement.recording import record_capture, record_refund


def open_current_database() -> sqlite3.Connection:
    connection: sqlite3.Connection = db.connect(":memory:")
    migrate.apply_pending(connection)
    connection.execute("INSERT INTO merchants (id, name, bank_account) VALUES ('m-100', 'Corner Bakery', 'ACCT-0100')")
    return connection


def open_legacy_database() -> sqlite3.Connection:
    connection: sqlite3.Connection = db.connect(":memory:")
    migrate.apply(connection, migrate.discover()[0])
    connection.execute("INSERT INTO merchants (id, name, bank_account) VALUES ('m-100', 'Corner Bakery', 'ACCT-0100')")
    return connection


class RefundCurrencyTest(unittest.TestCase):
    """Defect refunds-query-drops-currency-filter."""

    def test_refund_in_another_currency_is_not_deducted(self) -> None:
        connection: sqlite3.Connection = open_current_database()
        self.addCleanup(connection.close)
        record_capture(connection, "p-1", "m-100", "USD", Decimal("100.00"), "2024-03-01")
        record_capture(connection, "p-2", "m-100", "EUR", Decimal("50.00"), "2024-03-01")
        record_refund(connection, "p-2", Decimal("20.00"), "2024-03-02")
        dollar_day: Payout = settle(connection, "m-100", "USD", "2024-03-02")
        euro_day: Payout = settle(connection, "m-100", "EUR", "2024-03-02")
        self.assertEqual(dollar_day.refunds_minor, 0)
        self.assertEqual(euro_day.refunds_minor, 2000)


class LegacyAdjustmentsTest(unittest.TestCase):
    """Defect adjustments-left-in-major-units."""

    def test_migrated_adjustment_settles_in_minor_units(self) -> None:
        connection: sqlite3.Connection = open_legacy_database()
        self.addCleanup(connection.close)
        connection.execute(
            "INSERT INTO payments (id, merchant_id, currency, amount, status, captured_on) VALUES"
            " ('p-1', 'm-100', 'USD', 40.0, 'captured', '2024-02-28')"
        )
        connection.execute("INSERT INTO fees (payment_id, amount) VALUES ('p-1', 1.46)")
        connection.execute(
            "INSERT INTO adjustments (merchant_id, currency, day, amount, reason) VALUES"
            " ('m-100', 'USD', '2024-02-28', -15.0, 'chargeback fee')"
        )
        migrate.apply_pending(connection)
        payout: Payout = settle(connection, "m-100", "USD", "2024-02-28")
        self.assertEqual(payout.net_minor, 4000 - 146 - 1500)


class ZeroDecimalCurrencyTest(unittest.TestCase):
    """Defect migration-scales-every-currency-by-100."""

    def test_migrated_yen_amounts_match_newly_recorded_ones(self) -> None:
        connection: sqlite3.Connection = open_legacy_database()
        self.addCleanup(connection.close)
        connection.execute(
            "INSERT INTO payments (id, merchant_id, currency, amount, status, captured_on, refunded_amount, refunded_on)"
            " VALUES ('p-1', 'm-100', 'JPY', 1500.0, 'captured', '2024-02-28', 500.0, '2024-02-29')"
        )
        connection.execute("INSERT INTO fees (payment_id, amount) VALUES ('p-1', 54.0)")
        migrate.apply_pending(connection)
        record_capture(connection, "p-2", "m-100", "JPY", Decimal("1500"), "2024-03-01")
        migrated_day: Payout = settle(connection, "m-100", "JPY", "2024-02-28")
        refund_day: Payout = settle(connection, "m-100", "JPY", "2024-02-29")
        new_day: Payout = settle(connection, "m-100", "JPY", "2024-03-01")
        self.assertEqual(new_day.net_minor, 1446)
        self.assertEqual(migrated_day.net_minor, new_day.net_minor)
        self.assertEqual(refund_day.net_minor, -500)


if __name__ == "__main__":
    unittest.main()
