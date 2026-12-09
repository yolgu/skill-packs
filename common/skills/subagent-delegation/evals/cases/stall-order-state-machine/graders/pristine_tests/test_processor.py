import unittest

from fulfilment.events import EventType
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.projection import Order
from fulfilment.states import OrderState
from fulfilment.store import LogEntry
from tests.helpers import OrderStream, current, feed, new_processor, redelivered


class InOrderDeliveryTest(unittest.TestCase):
    def test_each_event_is_applied_once(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-100").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")

        outcomes: list[Outcome] = feed(processor, stream.events)

        self.assertEqual([Outcome.APPLIED] * 3, outcomes)
        order: Order = current(processor, "ORD-100")
        self.assertIs(OrderState.PACKED, order.state)
        self.assertEqual(3, order.last_sequence)
        self.assertEqual(4_990, order.amount_paid)

    def test_orders_are_sequenced_independently(self) -> None:
        processor: EventProcessor = new_processor(self)
        first: OrderStream = OrderStream("ORD-101").paid()
        second: OrderStream = OrderStream("ORD-102").paid(amount=1_000)

        feed(processor, [first.events[0], second.events[0], second.events[1], first.events[1]])

        self.assertIs(OrderState.PAID, current(processor, "ORD-101").state)
        self.assertEqual(1_000, current(processor, "ORD-102").amount_paid)


class OutOfOrderDeliveryTest(unittest.TestCase):
    def test_early_event_waits_for_the_gap(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-110").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")

        outcomes: list[Outcome] = feed(processor, stream.by_sequence(1, 3, 2))

        self.assertEqual([Outcome.APPLIED, Outcome.BUFFERED, Outcome.APPLIED], outcomes)
        self.assertIs(OrderState.PACKED, current(processor, "ORD-110").state)

    def test_event_before_creation_is_held(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-111").paid()

        self.assertEqual(Outcome.BUFFERED, processor.receive(stream.events[1]))
        self.assertIsNone(processor.order("ORD-111"))
        self.assertEqual(Outcome.APPLIED, processor.receive(stream.events[0]))
        self.assertIs(OrderState.PAID, current(processor, "ORD-111").state)

    def test_several_early_events_drain_in_sequence(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-112").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")
        stream.add(EventType.ORDER_SHIPPED, carrier="parcelco", tracking="PC-1")

        feed(processor, stream.by_sequence(1, 4, 3, 2))

        entries: list[LogEntry] = processor.history("ORD-112")
        applied: list[int] = [entry.sequence for entry in entries if entry.outcome == Outcome.APPLIED]
        self.assertEqual([1, 2, 3, 4], applied)
        self.assertIs(OrderState.SHIPPED, current(processor, "ORD-112").state)


class RedeliveryTest(unittest.TestCase):
    def test_redelivery_is_reported_as_duplicate(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-120").paid()

        feed(processor, stream.events)
        outcome: Outcome = processor.receive(redelivered(stream.events[1], restamp_ms=731))

        self.assertEqual(Outcome.DUPLICATE, outcome)
        self.assertEqual(4_990, current(processor, "ORD-120").amount_paid)

    def test_redelivery_of_a_held_event_is_duplicate(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-121").paid()

        outcomes: list[Outcome] = feed(processor, stream.by_sequence(2, 2, 1))

        self.assertEqual([Outcome.BUFFERED, Outcome.DUPLICATE, Outcome.APPLIED], outcomes)
        self.assertEqual(4_990, current(processor, "ORD-121").amount_paid)


class RejectedTransitionTest(unittest.TestCase):
    def test_rejected_event_consumes_its_sequence(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-130").paid()
        stream.add(EventType.ORDER_SHIPPED, carrier="parcelco", tracking="PC-2")
        stream.add(EventType.ORDER_CANCELLED, reason="customer_request")

        outcomes: list[Outcome] = feed(processor, stream.events)

        self.assertEqual([Outcome.APPLIED, Outcome.APPLIED, Outcome.REJECTED, Outcome.APPLIED], outcomes)
        order: Order = current(processor, "ORD-130")
        self.assertIs(OrderState.CANCELLED, order.state)
        self.assertEqual(4, order.last_sequence)


if __name__ == "__main__":
    unittest.main()
