"""Delivery keys for the at-least-once order bus.

The bus may hand the same message to us more than once. On a retry the relay
re-stamps `occurred_at_ms` with its own sub-second clock, so the milliseconds of
a redelivered copy can differ from the original; whole seconds are preserved.
Everything else in the message is passed through unchanged.
"""

import hashlib
import json

from fulfilment.events import Event, EventType, PayloadValue

KEY_LENGTH: int = 20

# The address check can place and release holds several times within a second.
HOLD_EVENT_TYPES: frozenset[EventType] = frozenset({EventType.HOLD_PLACED, EventType.HOLD_RELEASED})


def delivery_key(event: Event) -> str:
    """Stable identifier of one bus delivery, shared by every redelivered copy."""
    body: dict[str, str | int | dict[str, PayloadValue]] = {
        "order_id": event.order_id,
        "type": event.event_type.value,
        "occurred_at_s": event.occurred_at_ms // 1000,
        "payload": dict(event.payload),
    }
    if event.event_type in HOLD_EVENT_TYPES:
        body["sequence"] = event.sequence
    encoded: bytes = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:KEY_LENGTH]
