"""Builders shared by the test modules."""

import unittest
from dataclasses import replace

from fulfilment.events import Event, EventType, PayloadValue
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.projection import Order
from fulfilment.store import OrderStore

BASE_TIME_MS: int = 1_765_180_800_000


class OrderStream:
    """Events for one order, numbered the way the order service numbers them."""

    def __init__(self, order_id: str, start_ms: int = BASE_TIME_MS) -> None:
        self.order_id: str = order_id
        self._clock_ms: int = start_ms
        self.events: list[Event] = []

    def add(self, event_type: EventType, after_ms: int = 1_000, **payload: PayloadValue) -> Event:
        self._clock_ms += after_ms
        event: Event = Event(
            order_id=self.order_id,
            sequence=len(self.events) + 1,
            event_type=event_type,
            occurred_at_ms=self._clock_ms,
            payload=dict(payload),
        )
        self.events.append(event)
        return event

    def paid(self, amount: int = 4_990) -> "OrderStream":
        self.add(EventType.ORDER_CREATED, customer="c-100")
        self.add(EventType.PAYMENT_CAPTURED, amount=amount)
        return self

    def by_sequence(self, *sequences: int) -> list[Event]:
        return [self.events[sequence - 1] for sequence in sequences]


def redelivered(event: Event, restamp_ms: int) -> Event:
    """A copy of `event` as the bus relay hands it over on a retry."""
    second_start_ms: int = event.occurred_at_ms - event.occurred_at_ms % 1000
    return replace(event, occurred_at_ms=second_start_ms + restamp_ms)


def new_processor(test: unittest.TestCase) -> EventProcessor:
    store: OrderStore = OrderStore.open()
    test.addCleanup(store.close)
    return EventProcessor(store)


def feed(processor: EventProcessor, events: list[Event]) -> list[Outcome]:
    return [processor.receive(event) for event in events]


def current(processor: EventProcessor, order_id: str) -> Order:
    order: Order | None = processor.order(order_id)
    if order is None:
        raise AssertionError(f"order {order_id} was never stored")
    return order
