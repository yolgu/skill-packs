"""Delivery keys for the at-least-once order bus.

The bus may hand the same message to us more than once. A delivery is
identified by the full message body, including the millisecond timestamp.
"""

import hashlib
import json

from fulfilment.events import Event, PayloadValue

KEY_LENGTH: int = 20


def delivery_key(event: Event) -> str:
    """Stable identifier of one bus delivery, shared by every redelivered copy."""
    body: dict[str, str | int | dict[str, PayloadValue]] = {
        "order_id": event.order_id,
        "type": event.event_type.value,
        "occurred_at_ms": event.occurred_at_ms,
        "payload": dict(event.payload),
    }
    encoded: bytes = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()[:KEY_LENGTH]
