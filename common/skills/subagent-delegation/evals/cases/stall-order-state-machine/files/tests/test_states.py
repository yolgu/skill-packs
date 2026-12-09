import unittest

from fulfilment.events import EventType
from fulfilment.states import InvalidTransition, OrderState, allowed_events, next_state


class TransitionTableTest(unittest.TestCase):
    def test_happy_path_reaches_delivered(self) -> None:
        state: OrderState = OrderState.NEW
        for event_type in (
            EventType.ORDER_CREATED,
            EventType.PAYMENT_CAPTURED,
            EventType.ORDER_PACKED,
            EventType.ORDER_SHIPPED,
            EventType.ORDER_DELIVERED,
        ):
            state = next_state(state, event_type)
        self.assertIs(OrderState.DELIVERED, state)

    def test_hold_returns_order_to_paid(self) -> None:
        on_hold: OrderState = next_state(OrderState.PAID, EventType.HOLD_PLACED)
        self.assertIs(OrderState.ON_HOLD, on_hold)
        self.assertIs(OrderState.PAID, next_state(on_hold, EventType.HOLD_RELEASED))

    def test_order_on_hold_cannot_be_packed(self) -> None:
        with self.assertRaises(InvalidTransition):
            next_state(OrderState.ON_HOLD, EventType.ORDER_PACKED)

    def test_release_without_hold_is_invalid(self) -> None:
        with self.assertRaises(InvalidTransition) as raised:
            next_state(OrderState.PAID, EventType.HOLD_RELEASED)
        self.assertEqual("hold_released not allowed from paid", str(raised.exception))

    def test_failed_delivery_attempt_keeps_order_shipped(self) -> None:
        self.assertIs(OrderState.SHIPPED, next_state(OrderState.SHIPPED, EventType.DELIVERY_ATTEMPT_FAILED))

    def test_shipped_order_cannot_be_cancelled(self) -> None:
        with self.assertRaises(InvalidTransition):
            next_state(OrderState.SHIPPED, EventType.ORDER_CANCELLED)

    def test_refund_closes_cancelled_and_delivered_orders(self) -> None:
        self.assertIs(OrderState.REFUNDED, next_state(OrderState.CANCELLED, EventType.REFUND_ISSUED))
        self.assertIs(OrderState.REFUNDED, next_state(OrderState.DELIVERED, EventType.REFUND_ISSUED))

    def test_refunded_order_accepts_nothing(self) -> None:
        self.assertEqual([], allowed_events(OrderState.REFUNDED))


if __name__ == "__main__":
    unittest.main()
