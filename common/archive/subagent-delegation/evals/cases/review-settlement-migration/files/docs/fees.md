# Processor fees

The card processor charges every captured payment a percentage of the captured
amount plus a fixed part. The schedule per currency lives in
`settlement/fees.py` and mirrors the signed processor contract.

## Rounding

The processor computes the percentage part per payment and rounds it to the
currency's minor unit **half to even** (banker's rounding): 72.5 cents becomes
72, 73.5 cents becomes 74. The fixed part is already a whole number of minor
units. Our fee for a payment must equal the fee line on the processor's monthly
invoice to the minor unit, otherwise reconciliation reports a break for that
payment, so we apply the processor's rule and not our own.

## Refunds

Fees are not returned when a payment is refunded, fully or partly. A refunded
payment therefore still costs the merchant its full fee on the day it was
captured.
