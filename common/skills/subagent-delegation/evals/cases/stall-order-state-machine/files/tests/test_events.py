import unittest

from fulfilment.events import Event, EventType, MalformedEvent


class EventParsingTest(unittest.TestCase):
    def test_json_round_trip(self) -> None:
        event: Event = Event(
            order_id="ORD-7",
            sequence=2,
            event_type=EventType.PAYMENT_CAPTURED,
            occurred_at_ms=1_765_180_801_250,
            payload={"amount": 1_250, "method": "card"},
        )
        self.assertEqual(event, Event.from_json(event.to_json()))

    def test_unknown_type_is_rejected(self) -> None:
        with self.assertRaises(MalformedEvent):
            Event.from_message({"order_id": "ORD-7", "sequence": 1, "type": "teleported", "occurred_at_ms": 0})

    def test_sequence_must_be_positive(self) -> None:
        with self.assertRaises(MalformedEvent):
            Event.from_message({"order_id": "ORD-7", "sequence": 0, "type": "order_created", "occurred_at_ms": 0})

    def test_missing_fields_are_listed(self) -> None:
        with self.assertRaises(MalformedEvent) as raised:
            Event.from_message({"order_id": "ORD-7"})
        self.assertIn("sequence", str(raised.exception))
        self.assertIn("occurred_at_ms", str(raised.exception))

    def test_non_integer_amount_is_rejected(self) -> None:
        event: Event = Event(
            order_id="ORD-7",
            sequence=2,
            event_type=EventType.PAYMENT_CAPTURED,
            occurred_at_ms=0,
            payload={"amount": "12.50"},
        )
        with self.assertRaises(MalformedEvent):
            event.amount()


if __name__ == "__main__":
    unittest.main()
