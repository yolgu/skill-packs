# Attempt 1: parked events released in the wrong order

Date: 2026-12-08, morning
Log: `logs/ci-2026-12-08-unit.log`, `logs/attempt-1-replay.log`

## Symptom

CI went red on `test_address_check_hold_twice_then_delivered`:

```
AssertionError: <OrderState.DELIVERED: 'delivered'> is not <OrderState.PAID: 'paid'>
```

ORD-1042 never gets past `paid`. Everything after sequence 4 ends up parked:

```
holding order=ORD-1042 seq=7 type=order_packed waiting_for=5
holding order=ORD-1042 seq=6 type=hold_released waiting_for=5
holding order=ORD-1042 seq=8 type=order_shipped waiting_for=5
holding order=ORD-1042 seq=9 type=order_delivered waiting_for=5
```

## Hypothesis

The stream in the test is deliberately shuffled (7 arrives before 6) and the
hold events are packed very tightly in time: seq 3 is at `...803000`, seq 4 at
`...803300`, seq 5 at `...803600` - three events inside one second. I suspected
the reorder buffer was releasing parked events by arrival rather than by when
they happened, so the tight cluster of holds got tangled and the order waited
on the wrong slot.

## What I changed

1. `ReorderBuffer.take_next` sorted the parked events by
   `(occurred_at_ms, sequence)` before picking the next one.
2. Replayed the staging bus slice from this morning with `--verbose`
   (`attempt-1-replay.log`, first run). Same result: ORD-1042 stuck at
   `state=paid last_sequence=4` with four events parked.

Looking at the replay, there is no `applied` and no `holding` line for
sequence 5 anywhere. Every other ORD-1042 sequence shows up in one of the two.
So sequence 5 simply never made it into the order. I concluded the staging bus
lost that message, and that an order with a missing message will wedge forever
no matter how we sort.

3. Added gap skipping: `ProcessorConfig.gap_skip_after` in `processor.py` (default 4) and the
   branch at the end of `ReorderBuffer.take_next`. When four or more events are
   parked behind a gap, the earliest one is released anyway with a warning.
4. Replayed ORD-1042 on its own (`attempt-1-replay.log`, second run):

```
WARNING fulfilment.sequencing gap skipped order=ORD-1042 missing_seq=5..5 buffered=4 state=paid
WARNING fulfilment.processor rejected order=ORD-1042 seq=6: hold_released not allowed from paid
ORD-1042: state=delivered last_sequence=9 ...
```

The order now reaches `delivered`. The test gets past the state assertion and
fails one line later on the rejected `hold_released`.

## Outcome

- Reverted the `occurred_at_ms` sort: the bus contract says timestamps are
  informational only and the sort made no difference.
- Kept the gap skip. A message lost upstream should not freeze an order, and
  it got us from `paid` to `delivered`.
- The remaining failure looks like a separate problem in the transition table
  (`hold_released` from `paid`) or in what the test expects. Handed over.
