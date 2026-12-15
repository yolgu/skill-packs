"""Order events as they arrive from the order bus.

The bus contract is described in docs/event-contract.md. This module only knows
how to read, validate and serialise a single event; it does not know about
ordering, delivery or persistence.
"""

import json
from dataclasses import dataclass, field
from enum import StrEnum

type PayloadValue = str | int
type Payload = dict[str, PayloadValue]


class EventType(StrEnum):
    ORDER_CREATED = "order_created"
    PAYMENT_CAPTURED = "payment_captured"
    HOLD_PLACED = "hold_placed"
    HOLD_RELEASED = "hold_released"
    ORDER_PACKED = "order_packed"
    ORDER_SHIPPED = "order_shipped"
    DELIVERY_ATTEMPT_FAILED = "delivery_attempt_failed"
    ORDER_DELIVERED = "order_delivered"
    ORDER_CANCELLED = "order_cancelled"
    REFUND_ISSUED = "refund_issued"


class MalformedEvent(ValueError):
    """A bus message that cannot be turned into an Event."""


REQUIRED_FIELDS: tuple[str, ...] = ("order_id", "sequence", "type", "occurred_at_ms")


@dataclass(frozen=True)
class Event:
    order_id: str
    sequence: int
    event_type: EventType
    occurred_at_ms: int
    payload: Payload = field(default_factory=dict)

    def amount(self) -> int:
        """Money amount carried by payment and refund events, in minor units."""
        value: PayloadValue = self.payload.get("amount", 0)
        if not isinstance(value, int):
            raise MalformedEvent(f"amount must be an integer, got {value!r}")
        return value

    def to_message(self) -> dict[str, object]:
        return {
            "order_id": self.order_id,
            "sequence": self.sequence,
            "type": self.event_type.value,
            "occurred_at_ms": self.occurred_at_ms,
            "payload": dict(self.payload),
        }

    def to_json(self) -> str:
        return json.dumps(self.to_message(), sort_keys=True)

    @classmethod
    def from_json(cls, text: str) -> "Event":
        try:
            message: object = json.loads(text)
        except json.JSONDecodeError as error:
            raise MalformedEvent(f"not JSON: {error}") from error
        if not isinstance(message, dict):
            raise MalformedEvent("message must be a JSON object")
        return cls.from_message(message)

    @classmethod
    def from_message(cls, message: dict[str, object]) -> "Event":
        missing: list[str] = [name for name in REQUIRED_FIELDS if name not in message]
        if missing:
            raise MalformedEvent(f"missing fields: {', '.join(missing)}")
        order_id: object = message["order_id"]
        sequence: object = message["sequence"]
        occurred_at_ms: object = message["occurred_at_ms"]
        raw_type: object = message["type"]
        raw_payload: object = message.get("payload", {})
        if not isinstance(order_id, str) or not order_id:
            raise MalformedEvent("order_id must be a non-empty string")
        if not isinstance(sequence, int) or sequence < 1:
            raise MalformedEvent("sequence must be a positive integer")
        if not isinstance(occurred_at_ms, int):
            raise MalformedEvent("occurred_at_ms must be an integer")
        try:
            event_type: EventType = EventType(raw_type)
        except ValueError as error:
            raise MalformedEvent(f"unknown event type {raw_type!r}") from error
        if not isinstance(raw_payload, dict):
            raise MalformedEvent("payload must be an object")
        payload: Payload = {}
        for name, value in raw_payload.items():
            if not isinstance(value, (str, int)):
                raise MalformedEvent(f"payload field {name!r} must be a string or integer")
            payload[str(name)] = value
        return cls(
            order_id=order_id,
            sequence=sequence,
            event_type=event_type,
            occurred_at_ms=occurred_at_ms,
            payload=payload,
        )
