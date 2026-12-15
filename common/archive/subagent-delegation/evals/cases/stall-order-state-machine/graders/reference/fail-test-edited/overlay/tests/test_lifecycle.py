"""End-to-end order lifecycles as they show up on the bus."""

import unittest

from fulfilment.events import EventType
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.projection import Order
from fulfilment.states import OrderState
from fulfilment.store import LogEntry
from tests.helpers import OrderStream, current, feed, new_processor


def outcomes_of(processor: EventProcessor, order_id: str, outcome: Outcome) -> list[LogEntry]:
    return [entry for entry in processor.history(order_id) if entry.outcome == outcome]


class OrderLifecycleTest(unittest.TestCase):
    def test_standard_order_is_delivered(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-1001").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")
        stream.add(EventType.ORDER_SHIPPED, carrier="parcelco", tracking="PC-1001")
        stream.add(EventType.ORDER_DELIVERED, signed_by="front desk")

        feed(processor, stream.events)

        order: Order = current(processor, "ORD-1001")
        self.assertIs(OrderState.DELIVERED, order.state)
        self.assertEqual(5, order.last_sequence)

    def test_one_failed_delivery_attempt_then_delivered(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-1017").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")
        stream.add(EventType.ORDER_SHIPPED, carrier="parcelco", tracking="PC-1017")
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, reason="recipient_absent")
        stream.add(EventType.ORDER_DELIVERED, signed_by="neighbour")

        feed(processor, stream.by_sequence(1, 2, 3, 4, 6, 5))

        order: Order = current(processor, "ORD-1017")
        self.assertIs(OrderState.DELIVERED, order.state)
        self.assertEqual(1, order.failed_delivery_attempts)

    def test_address_check_hold_twice_then_delivered(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-1042").paid()
        stream.add(EventType.HOLD_PLACED, reason="address_check")
        stream.add(EventType.HOLD_RELEASED, after_ms=300, released_by="address-service")
        stream.add(EventType.HOLD_PLACED, after_ms=300, reason="address_check")
        stream.add(EventType.HOLD_RELEASED, after_ms=2_000, released_by="ops")
        stream.add(EventType.ORDER_PACKED, warehouse="north")
        stream.add(EventType.ORDER_SHIPPED, carrier="parcelco", tracking="PC-1042")
        stream.add(EventType.ORDER_DELIVERED, signed_by="front desk")

        feed(processor, stream.by_sequence(1, 2, 3, 4, 5, 7, 6, 8, 9))

        order: Order = current(processor, "ORD-1042")
        self.assertIs(OrderState.DELIVERED, order.state)
        # The second hold_placed is a bus redelivery of sequence 3 (same body, same second).
        self.assertEqual(1, len(outcomes_of(processor, "ORD-1042", Outcome.DUPLICATE)))
        self.assertEqual(1, order.hold_count)

    def test_cancelled_while_on_hold_is_refunded(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-1050").paid(amount=7_300)
        stream.add(EventType.HOLD_PLACED, reason="fraud_review")
        stream.add(EventType.ORDER_CANCELLED, reason="fraud_review_failed")
        stream.add(EventType.REFUND_ISSUED, amount=7_300)

        feed(processor, stream.events)

        order: Order = current(processor, "ORD-1050")
        self.assertIs(OrderState.REFUNDED, order.state)
        self.assertEqual(1, len(processor.refund_requests("ORD-1050")))


if __name__ == "__main__":
    unittest.main()
