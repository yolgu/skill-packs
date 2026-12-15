# Order bus event contract

Every message on the order bus is a JSON object:

```json
{
  "order_id": "ORD-1042",
  "sequence": 3,
  "type": "hold_placed",
  "occurred_at_ms": 1765180803000,
  "payload": {"reason": "address_check"}
}
```

| Field | Meaning |
| --- | --- |
| `order_id` | Order the event belongs to. |
| `sequence` | Assigned by the order service when the event is produced. Starts at 1 for each order and increases by exactly one per event. |
| `type` | One of the event types below. |
| `occurred_at_ms` | When the producer says the event happened, in Unix milliseconds. Informational; never used for ordering. |
| `payload` | Type-specific fields. Values are strings or integers; money is in minor units. |

## Event types

| Type | Producer | Payload |
| --- | --- | --- |
| `order_created` | checkout | `customer` |
| `payment_captured` | payments | `amount` |
| `hold_placed` | address check, risk engine, stock check | `reason` |
| `hold_released` | address check, risk engine, ops | `released_by` |
| `order_packed` | warehouse | `warehouse` |
| `order_shipped` | warehouse | `carrier`, `tracking` |
| `delivery_attempt_failed` | carrier integration | `reason` |
| `order_delivered` | carrier integration | `signed_by` |
| `order_cancelled` | checkout, ops, risk engine | `reason` |
| `refund_issued` | payments | `amount` |

Holds and failed delivery attempts can repeat on the same order. The address
check in particular re-evaluates on every address change and can place and
release a hold several times in quick succession.

## Delivery guarantees

- **At least once.** A message may be delivered more than once. The relay
  retries until it gets an acknowledgement, so a retried message can arrive
  long after the original.
- **Redelivered copies** carry the same `order_id`, `sequence`, `type` and
  `payload`. The relay re-stamps `occurred_at_ms` from its own clock on a
  retry; only the whole seconds are guaranteed to match the original.
- **No ordering across partitions.** Messages of one order normally arrive in
  sequence order, but a retry or a partition rebalance can deliver a later
  sequence first. Consumers order by `sequence`.
- **No gaps at the source.** The order service never skips a sequence number.
  A missing number means the message is still in flight.
