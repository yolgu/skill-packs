import unittest

from fulfilment.events import Event, EventType
from fulfilment.projection import Order
from fulfilment.states import OrderState
from fulfilment.store import LogEntry, OrderStore
from tests.helpers import OrderStream


class OrderStoreTest(unittest.TestCase):
    def setUp(self) -> None:
        self.store: OrderStore = OrderStore.open()
        self.addCleanup(self.store.close)

    def test_order_round_trip(self) -> None:
        order: Order = Order.empty("ORD-200")
        stored: Order = order.apply(OrderStream("ORD-200").add(EventType.ORDER_CREATED))

        with self.store.transaction():
            self.store.save_order(stored)

        self.assertEqual(stored, self.store.load_order("ORD-200"))
        self.assertIs(OrderState.CREATED, stored.state)

    def test_unknown_order_is_none(self) -> None:
        self.assertIsNone(self.store.load_order("ORD-404"))

    def test_pending_events_come_back_in_sequence_order(self) -> None:
        stream: OrderStream = OrderStream("ORD-201").paid()
        stream.add(EventType.ORDER_PACKED, warehouse="north")
        with self.store.transaction():
            for event in stream.by_sequence(3, 2):
                self.store.add_pending(event)

        pending: list[Event] = self.store.pending_events("ORD-201")

        self.assertEqual([2, 3], [event.sequence for event in pending])
        self.assertEqual(stream.events[2], pending[1])

    def test_failed_transaction_leaves_nothing_behind(self) -> None:
        event: Event = OrderStream("ORD-202").add(EventType.ORDER_CREATED)
        with self.assertRaises(RuntimeError):
            with self.store.transaction():
                self.store.record_delivery("k-1", event)
                self.store.append_log(event, "applied", "new -> created")
                raise RuntimeError("disk full")

        self.assertFalse(self.store.has_delivery("k-1"))
        self.assertEqual([], self.store.log_entries("ORD-202"))

    def test_log_keeps_arrival_order(self) -> None:
        stream: OrderStream = OrderStream("ORD-203").paid()
        with self.store.transaction():
            self.store.append_log(stream.events[1], "buffered", "waiting for sequence 1")
            self.store.append_log(stream.events[0], "applied", "new -> created")

        entries: list[LogEntry] = self.store.log_entries("ORD-203")

        self.assertEqual([2, 1], [entry.sequence for entry in entries])


if __name__ == "__main__":
    unittest.main()
