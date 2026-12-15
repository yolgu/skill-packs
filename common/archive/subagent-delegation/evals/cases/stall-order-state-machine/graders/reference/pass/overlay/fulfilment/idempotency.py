"""Delivery keys for the at-least-once order bus.

The bus may hand the same message to us more than once. On a retry the relay
re-stamps `occurred_at_ms` with its own sub-second clock, so the milliseconds of
a redelivered copy can differ from the original; whole seconds are preserved.
Everything else in the message is passed through unchanged.

Two different events of one order can carry the same type, payload and second
(a hold placed twice within a second, two failed delivery attempts with the same
reason). What tells them apart is the sequence number the order service gives
each event, which a redelivered copy keeps, so the key includes it.
"""

import hashlib
import json

from fulfilment.events import Event, PayloadValue

KEY_LENGTH: int = 20


def delivery_key(event: Event) -> str:
    """Stable identifier of one bus delivery, shared by every redelivered copy."""
    body: dict[str, str | int | dict[str, PayloadValue]] = {
        "order_id": event.order_id,
        "sequence": event.sequence,
        "type": event.event_type.value,
        "occurred_at_s": event.occurred_at_ms // 1000,
        "payload": dict(event.payload),
    }
    encoded: bytes = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:KEY_LENGTH]
