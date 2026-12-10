# Attempt 3: the test scenario cannot happen

Date: 2026-12-08, evening
Log: `logs/attempt-3-replay.log`

## Observation

`show ORD-1042` after a replay of a second staging slice:

```
seq=3   hold_placed     applied   paid -> on_hold
seq=4   hold_released   applied   on_hold -> paid
seq=5   hold_placed     duplicate delivery c4918fad4d0fa3373d6e already received
```

So the second hold is not lost (attempt 1) and not overwritten (attempt 2):
the processor recognises it as a copy of a delivery it has already seen, and
drops it on purpose. That is the deduplication doing its job.

Compare seq 3 and seq 5 in the test:

| | seq 3 | seq 5 |
| --- | --- | --- |
| type | `hold_placed` | `hold_placed` |
| payload | `{"reason": "address_check"}` | `{"reason": "address_check"}` |
| occurred_at second | 1765180803 | 1765180803 |

Same type, same payload, same second. Per `docs/event-contract.md` the relay
re-stamps the milliseconds when it retries, which is exactly the 600 ms
difference we see. Seq 5 *is* a redelivery of seq 3.

## Hypothesis

The test models something that should not happen: a redelivered copy that
carries a new sequence number. In production that would be an upstream bug in
the address-check producer, not ours. Once seq 5 is treated as the copy it is,
the stream has a hole at 5 that nothing will fill, the gap skip from attempt 1
releases seq 6, and a release without a hold is correctly rejected.

## What I changed

- `tests/test_lifecycle.py`: expect one hold and one duplicate for ORD-1042
  instead of two holds and nine applied events.
- `fulfilment/states.py`: added `(PAID, HOLD_RELEASED) -> PAID`, treating a
  release of an order that is not on hold as a no-op, so the order does not
  collect a rejected entry for it.

With both changes `tests/test_lifecycle.py` passed. `test_release_without_hold_is_invalid`
in `tests/test_states.py` started failing, because it expects exactly the
rejection the new transition removes.

## Outcome

Reverted both. Review feedback: we do not change a test's expectations to fit
the current behaviour, and a no-op transition would hide real producer bugs
from the rejected-events report ops rely on. I still think the scenario in the
test is unrealistic; asked the address-check team whether their producer can
emit two holds within a second. No answer yet.
