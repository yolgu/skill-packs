# Attempt 2: SQLite transaction isolation losing writes

Date: 2026-12-08, afternoon
Log: `logs/attempt-2-sqlite.log`

## Starting point

After attempt 1 the order reaches `delivered`, but the test fails on:

```
LogEntry(order_id='ORD-1042', sequence=6, event_type='hold_released',
         outcome='rejected', detail='hold_released not allowed from paid')
```

Sequence 6 is a release, so the order must have been on hold when it arrived.
It was not: the order row said `paid`. That means the second `hold_placed`
(seq 5) did reach us - but its state change did not survive.

## Hypothesis

Python's `sqlite3` module in legacy transaction mode only issues an implicit
`BEGIN` before data-modifying statements. The processor reads the order row and
the parked events before it writes anything, so those reads run outside the
transaction. My theory: the seq 5 write and the reads of the next messages
interleave, the next message reads a stale order row (`paid`) and overwrites
the `on_hold` written for seq 5 when it saves.

Evidence from the run with explicit transactions:

```
BEGIN IMMEDIATE
applied order=ORD-1042 seq=4 type=hold_released on_hold->paid
COMMIT total_changes=12
BEGIN IMMEDIATE
dedup hit order=ORD-1042 seq=5 type=hold_placed key=c4918fad4d0fa3373d6e
COMMIT total_changes=13
BEGIN IMMEDIATE
holding order=ORD-1042 seq=7 type=order_packed waiting_for=5
COMMIT total_changes=17
```

Every other message commits three or four changes (delivery record, order row,
log line, pending row). The seq 5 transaction commits exactly one. The database
after the run agrees that something is missing:

```
sqlite> SELECT count(*) FROM deliveries WHERE order_id = 'ORD-1042';
8
```

Nine messages went in for ORD-1042, eight delivery rows came out.

## What I changed

- `OrderStore.__init__`: `connection.isolation_level = None` (autocommit, so
  the module stops managing transactions).
- `OrderStore.transaction`: explicit `BEGIN IMMEDIATE` / `COMMIT` /
  `ROLLBACK`, so the reads at the start of `_receive` are inside the same
  transaction as the writes.

## Outcome

No change at all. Same failure, same counts, the seq 5 transaction still
commits a single change. With autocommit off and `BEGIN IMMEDIATE` around the
whole receive, a stale read inside one connection should be impossible, so
either the in-memory database behaves differently from a file database here or
the lost write happens somewhere I did not instrument.

Reverted both changes; they did not help and the legacy mode is what the rest
of the code was written against. Next step would be a file-backed database and
`PRAGMA journal_mode=WAL` to rule out the in-memory special case.
