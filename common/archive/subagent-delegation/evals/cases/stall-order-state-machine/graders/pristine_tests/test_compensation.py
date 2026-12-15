import unittest

from fulfilment.compensation import RefundRequest
from fulfilment.events import EventType
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.states import OrderState
from tests.helpers import OrderStream, current, feed, new_processor


class CancellationRefundTest(unittest.TestCase):
    def test_cancelling_a_paid_order_requests_a_refund(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-300").paid(amount=2_500)
        stream.add(EventType.ORDER_CANCELLED, reason="customer_request")

        feed(processor, stream.events)

        self.assertEqual(
            [RefundRequest(order_id="ORD-300", amount=2_500, reason="order_cancelled")],
            processor.refund_requests("ORD-300"),
        )

    def test_cancelling_before_payment_owes_nothing(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-301")
        stream.add(EventType.ORDER_CREATED, customer="c-100")
        stream.add(EventType.ORDER_CANCELLED, reason="customer_request")

        feed(processor, stream.events)

        self.assertIs(OrderState.CANCELLED, current(processor, "ORD-301").state)
        self.assertEqual([], processor.refund_requests("ORD-301"))

    def test_refund_issued_closes_the_order(self) -> None:
        processor: EventProcessor = new_processor(self)
        stream: OrderStream = OrderStream("ORD-302").paid(amount=2_500)
        stream.add(EventType.ORDER_CANCELLED, reason="customer_request")
        stream.add(EventType.REFUND_ISSUED, amount=2_500)

        outcomes: list[Outcome] = feed(processor, stream.events)

        self.assertEqual([Outcome.APPLIED] * 4, outcomes)
        self.assertIs(OrderState.REFUNDED, current(processor, "ORD-302").state)
        self.assertEqual(0, current(processor, "ORD-302").outstanding_payment)


if __name__ == "__main__":
    unittest.main()
