# settlement

Back-office service that turns the card processor's payment events into daily
merchant payouts and the bank file that pays them.

## What a payout is

For each merchant, currency and calendar day:

    payout = captured payments - refunds issued - processor fees + adjustments

- A payment counts toward the day it was **captured**. Authorized and failed
  payments are never paid out.
- A refund is deducted on the day it is **issued**, not on the day the payment
  was captured. A payment captured on Monday and fully refunded on Wednesday
  pays its gross minus fee on Monday and costs the refund on Wednesday.
- Processor fees are charged per captured payment and are not returned on
  refunds (see `docs/fees.md`).
- Adjustments are manual credits and debits booked by operations for a
  given day (`settlement/adjustments.py`).
- Each currency is settled on its own; amounts in different currencies are
  never added together.

All amounts are stored as integers in the currency's minor unit (cents for
USD, whole yen for JPY; see `settlement/currency.py`). Webhook amounts are
converted on the way in by `settlement/money.py`, rounding half up.

Payouts that net to zero or less are left out of the bank file; collections
recovers negative balances.

## Layout

- `settlement/recording.py` stores webhook events (captures, refunds, failures).
  Each refund is its own row, so a payment can be refunded in parts.
- `settlement/fees.py` holds the processor fee schedule.
- `settlement/payouts.py` computes payouts.
- `settlement/export.py` writes the bank payout file.
- `settlement/migrate.py` applies the scripts in `migrations/`, one transaction
  per script.

## Running the tests

    python3 -m unittest discover -s tests -t .

Production runs `python3 -c "from settlement import db, migrate; migrate.apply_pending(db.connect('settlement.db'))"`
before each deploy.
