import sqlite3
import unittest
from decimal import Decimal

from settlement import db, migrate
from settlement.export import payout_lines
from settlement.payouts import Payout, settle, settle_day
from settlement.recording import record_capture, record_failure, record_refund


def open_database() -> sqlite3.Connection:
    connection: sqlite3.Connection = db.connect(":memory:")
    migrate.apply_pending(connection)
    connection.executemany(
        "INSERT INTO merchants (id, name, bank_account) VALUES (?, ?, ?)",
        [("m-100", "Corner Bakery", "ACCT-0100"), ("m-200", "Harbor Books", "ACCT-0200")],
    )
    return connection


class SettleTest(unittest.TestCase):
    def setUp(self) -> None:
        self.connection: sqlite3.Connection = open_database()
        self.addCleanup(self.connection.close)

    def test_net_is_captured_minus_refunds_minus_fees(self) -> None:
        record_capture(self.connection, "p-1", "m-100", "USD", Decimal("40.00"), "2024-03-01")
        record_capture(self.connection, "p-2", "m-100", "USD", Decimal("10.00"), "2024-03-01")
        record_refund(self.connection, "p-2", Decimal("4.00"), "2024-03-01")
        payout: Payout = settle(self.connection, "m-100", "USD", "2024-03-01")
        self.assertEqual(payout.gross_minor, 5000)
        self.assertEqual(payout.refunds_minor, 400)
        self.assertEqual(payout.fees_minor, 116 + 30 + 29 + 30)
        self.assertEqual(payout.net_minor, 4395)

    def test_fully_refunded_payment_keeps_gross_and_fee_on_capture_day(self) -> None:
        record_capture(self.connection, "p-1", "m-100", "USD", Decimal("20.00"), "2024-03-01")
        record_refund(self.connection, "p-1", Decimal("20.00"), "2024-03-02")
        capture_day: Payout = settle(self.connection, "m-100", "USD", "2024-03-01")
        refund_day: Payout = settle(self.connection, "m-100", "USD", "2024-03-02")
        self.assertEqual(capture_day.net_minor, 2000 - 88)
        self.assertEqual(refund_day.net_minor, -2000)

    def test_partial_refunds_are_deducted_on_the_day_each_is_issued(self) -> None:
        record_capture(self.connection, "p-1", "m-100", "USD", Decimal("30.00"), "2024-03-01")
        record_refund(self.connection, "p-1", Decimal("5.00"), "2024-03-02")
        record_refund(self.connection, "p-1", Decimal("7.50"), "2024-03-03")
        self.assertEqual(settle(self.connection, "m-100", "USD", "2024-03-02").refunds_minor, 500)
        self.assertEqual(settle(self.connection, "m-100", "USD", "2024-03-03").refunds_minor, 750)

    def test_failed_payments_are_not_settled(self) -> None:
        record_failure(self.connection, "p-1", "m-100", "USD", Decimal("99.00"))
        record_capture(self.connection, "p-2", "m-100", "USD", Decimal("10.00"), "2024-03-01")
        self.connection.execute("UPDATE payments SET captured_on = '2024-03-01' WHERE id = 'p-1'")
        self.assertEqual(settle(self.connection, "m-100", "USD", "2024-03-01").gross_minor, 1000)

    def test_settle_day_lists_each_merchant_and_currency(self) -> None:
        record_capture(self.connection, "p-1", "m-100", "USD", Decimal("10.00"), "2024-03-01")
        record_capture(self.connection, "p-2", "m-200", "EUR", Decimal("10.00"), "2024-03-01")
        record_capture(self.connection, "p-3", "m-200", "EUR", Decimal("10.00"), "2024-03-02")
        payouts: list[Payout] = settle_day(self.connection, "2024-03-01")
        self.assertEqual([(p.merchant_id, p.currency) for p in payouts], [("m-100", "USD"), ("m-200", "EUR")])


class PayoutFileTest(unittest.TestCase):
    def test_lines_use_currency_digits_and_skip_non_positive_days(self) -> None:
        connection: sqlite3.Connection = open_database()
        self.addCleanup(connection.close)
        record_capture(connection, "p-1", "m-100", "USD", Decimal("10.00"), "2024-03-01")
        record_capture(connection, "p-2", "m-200", "JPY", Decimal("1500"), "2024-03-01")
        record_refund(connection, "p-1", Decimal("10.00"), "2024-03-02")
        lines: list[str] = payout_lines(connection, settle_day(connection, "2024-03-01") + settle_day(connection, "2024-03-02"))
        self.assertEqual(
            lines,
            ["merchant_id,bank_account,currency,amount", "m-100,ACCT-0100,USD,9.41", "m-200,ACCT-0200,JPY,1446"],
        )


if __name__ == "__main__":
    unittest.main()
