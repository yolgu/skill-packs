# fulfilment

The fulfilment service keeps the state of every order in step with the events
other services publish on the order bus: checkout, payments, the warehouse, the
carrier integration and the address check. It owns the order state machine, the
event log ops use to answer "what happened to this order", and the refund
outbox that the payments service drains.

## Layout

| Module | Responsibility |
| --- | --- |
| `fulfilment/events.py` | Parse and validate bus messages into `Event` values |
| `fulfilment/states.py` | Order states and the allowed transitions |
| `fulfilment/projection.py` | `Order`: the current picture of one order, built by applying events |
| `fulfilment/idempotency.py` | Delivery keys used to drop redelivered messages |
| `fulfilment/sequencing.py` | Per-order ordering by sequence number, parking early events |
| `fulfilment/compensation.py` | Refunds owed when a paid order is cancelled |
| `fulfilment/store.py` | SQLite tables for orders, deliveries, pending events, event log, refund outbox |
| `fulfilment/processor.py` | `EventProcessor` and its settings: one transaction per received message |
| `fulfilment/__main__.py` | Command line for ingesting a bus dump and inspecting an order |

The bus contract (fields, ordering and redelivery guarantees) is in
[docs/event-contract.md](docs/event-contract.md).

## Order states

```
new -> created -> paid -> packed -> shipped -> delivered -> refunded
                   |  ^                |  ^
                   v  |                +--+ delivery_attempt_failed
                  on_hold
created / paid / on_hold / packed -> cancelled -> refunded
```

A paid order that is cancelled gets a refund request in the outbox. The order
reaches `refunded` when the payments service reports `refund_issued`.

## What happens to a message

Every message the processor receives ends up with exactly one outcome in the
event log:

- `applied`: the transition was made.
- `buffered`: an earlier sequence number is still missing; the event waits in
  `pending_events` and is applied as soon as the gap is filled.
- `duplicate`: the same delivery was already received.
- `stale`: the sequence slot was already consumed by another message.
- `rejected`: the state machine does not allow the transition. The sequence slot
  is consumed anyway so later events for the order keep flowing; ops follow up
  on rejected entries by hand.

Parked events that become in turn are applied right after the message that
filled the gap, in the same transaction, and get their own log lines.

## Running

Python 3.12 or newer, standard library only.

```
python3 -m unittest discover -s tests -t .
python3 -m fulfilment --db orders.db ingest bus-dump.jsonl
python3 -m fulfilment --db orders.db show ORD-1042
python3 -m fulfilment --db orders.db --verbose ingest bus-dump.jsonl   # debug traces
```

`ingest` prints a count per outcome; `show` prints the order and its event log.
