# Store money as integer minor units; split refunds out of payments

## Why

Amounts are stored as REAL major units today. Float sums drift by fractions of
a cent, and a few legacy rows still carry sub-cent values from the FX
conversion we retired last year, so payouts occasionally differ from the
processor's statement by a cent. Separately, a payment can only hold one refund
total and the date of its latest refund, so two partial refunds issued on
different days are both deducted on the later day.

## What changes

- Schema migration `migrations/0002_minor_units.py`:
  - `payments.amount` (REAL) becomes `payments.amount_minor` (INTEGER).
  - `payments.refunded_amount` / `payments.refunded_on` move to a new `refunds`
    table, one row per refund. Each legacy refund total becomes one row.
  - `fees.amount` (REAL) becomes `fees.amount_minor` (INTEGER).
- `settlement/money.py` converts webhook amounts (Decimal, major units) to
  minor units on the way in and formats them for the bank file.
- Recording, fee calculation, payouts and the bank file work in minor units.
- Refunds are recorded as separate rows, so partial refunds land on the day
  each one is issued.

## Requirements

1. After the migration, every money amount the settlement reads is an integer
   number of the currency's minor unit. Nothing downstream may mix major and
   minor units.
2. Legacy values are converted with **round half up** to the minor unit
   (10.125 USD becomes 1013). New amounts arriving from the webhook use the same
   rule. Processor fees keep following the processor's own rounding
   (`docs/fees.md`).
3. For every merchant, currency and day that has already been paid out, the
   payout computed after the migration equals the payout computed before it,
   in minor units. Payout files for past days are re-generated from the
   database during audits, so they must not change.
4. The migration runs once per database. It runs inside the runner's
   transaction (`settlement/migrate.py`): if it fails, nothing is changed and it
   can be run again.

## Rollout

The migration runs during the deploy, before the 06:00 payout job. Once that job
has sent the bank file, the payouts cannot be recalled, so this needs to be
right before it merges.

## Testing

- `tests/test_migration.py` migrates a database with representative legacy rows
  and checks amounts, refund rows and past settlements.
- Existing payout, fee and bank file tests are ported to minor units.

All tests pass: `python3 -m unittest discover -s tests -t .`
