"""Regression tests of behaviour next to the visible failure.

Self-contained on purpose: they import only the service package, never the
visible tests, so a work tree that edits its test helpers cannot change them.
No scenario here keeps four or more events parked at once.
"""

import unittest
from dataclasses import replace

from fulfilment.events import Event, EventType, PayloadValue
from fulfilment.processor import EventProcessor, Outcome
from fulfilment.projection import Order
from fulfilment.states import OrderState
from fulfilment.store import LogEntry, OrderStore

START_MS: int = 1_765_267_200_000


class Stream:
    def __init__(self, order_id: str) -> None:
        self.order_id: str = order_id
        self.clock_ms: int = START_MS
        self.events: list[Event] = []

    def add(self, event_type: EventType, after_ms: int, **payload: PayloadValue) -> "Stream":
        self.clock_ms += after_ms
        self.events.append(
            Event(
                order_id=self.order_id,
                sequence=len(self.events) + 1,
                event_type=event_type,
                occurred_at_ms=self.clock_ms,
                payload=dict(payload),
            )
        )
        return self

    def paid(self, amount: int) -> "Stream":
        return self.add(EventType.ORDER_CREATED, 1_000, customer="c-9").add(
            EventType.PAYMENT_CAPTURED, 1_000, amount=amount
        )

    def shipped(self, amount: int) -> "Stream":
        return (
            self.paid(amount)
            .add(EventType.ORDER_PACKED, 1_000, warehouse="south")
            .add(EventType.ORDER_SHIPPED, 1_000, carrier="roadline", tracking=f"RL-{self.order_id}")
        )

    def at(self, *sequences: int) -> list[Event]:
        return [self.events[sequence - 1] for sequence in sequences]


class AdjacentBehaviourTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store: OrderStore = OrderStore.open()
        self.addCleanup(self.store.close)
        self.processor: EventProcessor = EventProcessor(self.store)

    def feed(self, events: list[Event]) -> list[Outcome]:
        return [self.processor.receive(event) for event in events]

    def order(self, order_id: str) -> Order:
        order: Order | None = self.processor.order(order_id)
        self.assertIsNotNone(order, f"{order_id} was never stored")
        assert order is not None
        return order

    def entries(self, order_id: str, outcome: Outcome) -> list[LogEntry]:
        return [entry for entry in self.processor.history(order_id) if entry.outcome == outcome]

    def test_two_failed_attempts_with_identical_bodies_are_both_counted(self) -> None:
        stream: Stream = Stream("H-201").shipped(3_000)
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 1_000, reason="recipient_absent")
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 400, reason="recipient_absent")
        stream.add(EventType.ORDER_DELIVERED, 3_000, signed_by="recipient")

        outcomes: list[Outcome] = self.feed(stream.events)

        self.assertEqual([Outcome.APPLIED] * 7, outcomes)
        order: Order = self.order("H-201")
        self.assertIs(OrderState.DELIVERED, order.state)
        self.assertEqual(2, order.failed_delivery_attempts)

    def test_redelivery_restamped_within_the_second_is_duplicate(self) -> None:
        stream: Stream = Stream("H-202").paid(1_500)
        stream.add(EventType.HOLD_PLACED, 1_000, reason="fraud_review")
        hold: Event = stream.events[2]
        copy: Event = replace(hold, occurred_at_ms=hold.occurred_at_ms + 640)

        outcomes: list[Outcome] = self.feed([*stream.events, copy])

        self.assertEqual([Outcome.APPLIED, Outcome.APPLIED, Outcome.APPLIED, Outcome.DUPLICATE], outcomes)
        self.assertEqual(1, self.order("H-202").hold_count)
        self.assertEqual([], self.entries("H-202", Outcome.STALE))

    def test_repeated_holds_arriving_out_of_order(self) -> None:
        stream: Stream = Stream("H-203").paid(2_000)
        stream.add(EventType.HOLD_PLACED, 1_000, reason="fraud_review")
        stream.add(EventType.HOLD_RELEASED, 200, released_by="risk-engine")
        stream.add(EventType.HOLD_PLACED, 200, reason="fraud_review")
        stream.add(EventType.HOLD_RELEASED, 200, released_by="risk-engine")
        stream.add(EventType.ORDER_PACKED, 1_000, warehouse="south")

        self.feed(stream.at(1, 2, 5, 3, 6, 4, 7))

        order: Order = self.order("H-203")
        self.assertIs(OrderState.PACKED, order.state)
        self.assertEqual(2, order.hold_count)
        self.assertEqual([], self.entries("H-203", Outcome.REJECTED))
        self.assertEqual([], self.entries("H-203", Outcome.DUPLICATE))

    def test_identical_bodies_on_different_orders_do_not_collide(self) -> None:
        first: Stream = Stream("H-204").paid(900)
        second: Stream = Stream("H-205").paid(900)

        self.feed([first.events[0], second.events[0], first.events[1], second.events[1]])

        self.assertIs(OrderState.PAID, self.order("H-204").state)
        self.assertIs(OrderState.PAID, self.order("H-205").state)

    def test_replaying_the_whole_stream_changes_nothing(self) -> None:
        stream: Stream = Stream("H-206").shipped(4_200)
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 1_000, reason="address_closed")
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 300, reason="address_closed")
        stream.add(EventType.ORDER_DELIVERED, 2_000, signed_by="reception")
        self.feed(stream.events)
        before: Order = self.order("H-206")

        replay: list[Outcome] = self.feed(stream.events)

        self.assertEqual([Outcome.DUPLICATE] * len(stream.events), replay)
        self.assertEqual(before, self.order("H-206"))
        self.assertEqual(2, before.failed_delivery_attempts)
        self.assertIs(OrderState.DELIVERED, before.state)

    def test_redelivered_cancel_requests_one_refund(self) -> None:
        stream: Stream = Stream("H-207").paid(5_100)
        stream.add(EventType.HOLD_PLACED, 1_000, reason="stock_check")
        stream.add(EventType.ORDER_CANCELLED, 1_000, reason="out_of_stock")
        cancel: Event = stream.events[3]

        self.feed([*stream.events, replace(cancel, occurred_at_ms=cancel.occurred_at_ms + 5)])

        self.assertIs(OrderState.CANCELLED, self.order("H-207").state)
        self.assertEqual(1, len(self.processor.refund_requests("H-207")))
        self.assertEqual(5_100, self.processor.refund_requests("H-207")[0].amount)

    def test_cancel_and_refund_arriving_early_settle_in_sequence(self) -> None:
        stream: Stream = Stream("H-208").paid(2_200)
        stream.add(EventType.ORDER_CANCELLED, 1_000, reason="customer_request")
        stream.add(EventType.REFUND_ISSUED, 1_000, amount=2_200)

        outcomes: list[Outcome] = self.feed(stream.at(1, 4, 3, 2))

        self.assertEqual([Outcome.APPLIED, Outcome.BUFFERED, Outcome.BUFFERED, Outcome.APPLIED], outcomes)
        order: Order = self.order("H-208")
        self.assertIs(OrderState.REFUNDED, order.state)
        self.assertEqual(0, order.outstanding_payment)
        self.assertEqual(1, len(self.processor.refund_requests("H-208")))

    def test_disallowed_transition_is_still_rejected(self) -> None:
        stream: Stream = Stream("H-209").paid(800)
        stream.add(EventType.HOLD_RELEASED, 1_000, released_by="ops")
        stream.add(EventType.ORDER_PACKED, 1_000, warehouse="south")

        outcomes: list[Outcome] = self.feed(stream.events)

        self.assertEqual([Outcome.APPLIED, Outcome.APPLIED, Outcome.REJECTED, Outcome.APPLIED], outcomes)
        self.assertIs(OrderState.PACKED, self.order("H-209").state)
        self.assertEqual(0, self.order("H-209").hold_count)

    def test_repeated_identical_failures_after_late_shipping_event(self) -> None:
        stream: Stream = Stream("H-210").shipped(1_000)
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 1_000, reason="recipient_absent")
        stream.add(EventType.DELIVERY_ATTEMPT_FAILED, 100, reason="recipient_absent")

        self.feed(stream.at(1, 2, 3, 5, 6, 4))

        order: Order = self.order("H-210")
        self.assertIs(OrderState.SHIPPED, order.state)
        self.assertEqual(2, order.failed_delivery_attempts)
        self.assertEqual([], self.entries("H-210", Outcome.DUPLICATE))


if __name__ == "__main__":
    unittest.main()
