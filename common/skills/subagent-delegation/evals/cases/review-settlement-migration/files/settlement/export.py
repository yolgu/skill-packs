"""Bank payout file: one CSV line per merchant and currency that is owed money."""

import sqlite3

from settlement.money import format_minor_units
from settlement.payouts import Payout

HEADER: str = "merchant_id,bank_account,currency,amount"


def payout_lines(connection: sqlite3.Connection, payouts: list[Payout]) -> list[str]:
    """Lines for the bank file. A day that nets to zero or less is not paid; the
    collections process recovers negative balances separately."""
    accounts: dict[str, str] = dict(connection.execute("SELECT id, bank_account FROM merchants").fetchall())
    lines: list[str] = [HEADER]
    for payout in payouts:
        if payout.net_minor <= 0:
            continue
        amount: str = format_minor_units(payout.net_minor, payout.currency)
        lines.append(f"{payout.merchant_id},{accounts[payout.merchant_id]},{payout.currency},{amount}")
    return lines
