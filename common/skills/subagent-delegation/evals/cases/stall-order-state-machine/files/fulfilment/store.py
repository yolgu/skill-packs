"""SQLite persistence for orders, pending events, deliveries and the event log.

One OrderStore wraps one connection. The processor opens a transaction per
received message, so everything a single message causes - the delivery record,
the order row, pending events, the log lines and refund requests - commits or
rolls back together.
"""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fulfilment.compensation import RefundRequest
from fulfilment.events import Event
from fulfilment.projection import Order
from fulfilment.states import OrderState

SCHEMA: str = """
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY,
    state TEXT NOT NULL,
    last_sequence INTEGER NOT NULL,
    amount_paid INTEGER NOT NULL,
    amount_refunded INTEGER NOT NULL,
    hold_count INTEGER NOT NULL,
    failed_delivery_attempts INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
    delivery_key TEXT PRIMARY KEY,
    order_id TEXT NOT NULL,
    sequence INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS pending_events (
    order_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    body TEXT NOT NULL,
    PRIMARY KEY (order_id, sequence)
);
CREATE TABLE IF NOT EXISTS event_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    sequence INTEGER NOT NULL,
    event_type TEXT NOT NULL,
    outcome TEXT NOT NULL,
    detail TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS refund_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id TEXT NOT NULL,
    amount INTEGER NOT NULL,
    reason TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class LogEntry:
    order_id: str
    sequence: int
    event_type: str
    outcome: str
    detail: str


class OrderStore:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._connection: sqlite3.Connection = connection
        self._connection.executescript(SCHEMA)

    @classmethod
    def open(cls, path: str = ":memory:") -> "OrderStore":
        return cls(sqlite3.connect(path))

    def close(self) -> None:
        self._connection.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        try:
            yield
        except BaseException:
            self._connection.rollback()
            raise
        self._connection.commit()

    # orders

    def load_order(self, order_id: str) -> Order | None:
        row: tuple[str, str, int, int, int, int, int] | None = self._connection.execute(
            "SELECT order_id, state, last_sequence, amount_paid, amount_refunded, hold_count,"
            " failed_delivery_attempts FROM orders WHERE order_id = ?",
            (order_id,),
        ).fetchone()
        if row is None:
            return None
        return Order(
            order_id=row[0],
            state=OrderState(row[1]),
            last_sequence=row[2],
            amount_paid=row[3],
            amount_refunded=row[4],
            hold_count=row[5],
            failed_delivery_attempts=row[6],
        )

    def save_order(self, order: Order) -> None:
        self._connection.execute(
            "INSERT INTO orders (order_id, state, last_sequence, amount_paid, amount_refunded, hold_count,"
            " failed_delivery_attempts) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (order_id) DO UPDATE SET state = excluded.state,"
            " last_sequence = excluded.last_sequence, amount_paid = excluded.amount_paid,"
            " amount_refunded = excluded.amount_refunded, hold_count = excluded.hold_count,"
            " failed_delivery_attempts = excluded.failed_delivery_attempts",
            (
                order.order_id,
                order.state.value,
                order.last_sequence,
                order.amount_paid,
                order.amount_refunded,
                order.hold_count,
                order.failed_delivery_attempts,
            ),
        )

    # deliveries

    def has_delivery(self, delivery_key: str) -> bool:
        row: tuple[int] | None = self._connection.execute(
            "SELECT 1 FROM deliveries WHERE delivery_key = ?", (delivery_key,)
        ).fetchone()
        return row is not None

    def record_delivery(self, delivery_key: str, event: Event) -> None:
        self._connection.execute(
            "INSERT INTO deliveries (delivery_key, order_id, sequence) VALUES (?, ?, ?)",
            (delivery_key, event.order_id, event.sequence),
        )

    # pending events

    def add_pending(self, event: Event) -> None:
        self._connection.execute(
            "INSERT OR REPLACE INTO pending_events (order_id, sequence, body) VALUES (?, ?, ?)",
            (event.order_id, event.sequence, event.to_json()),
        )

    def pending_events(self, order_id: str) -> list[Event]:
        rows: list[tuple[str]] = self._connection.execute(
            "SELECT body FROM pending_events WHERE order_id = ? ORDER BY sequence", (order_id,)
        ).fetchall()
        return [Event.from_json(row[0]) for row in rows]

    def remove_pending(self, event: Event) -> None:
        self._connection.execute(
            "DELETE FROM pending_events WHERE order_id = ? AND sequence = ?", (event.order_id, event.sequence)
        )

    # event log

    def append_log(self, event: Event, outcome: str, detail: str) -> None:
        self._connection.execute(
            "INSERT INTO event_log (order_id, sequence, event_type, outcome, detail) VALUES (?, ?, ?, ?, ?)",
            (event.order_id, event.sequence, event.event_type.value, outcome, detail),
        )

    def log_entries(self, order_id: str) -> list[LogEntry]:
        rows: list[tuple[str, int, str, str, str]] = self._connection.execute(
            "SELECT order_id, sequence, event_type, outcome, detail FROM event_log WHERE order_id = ? ORDER BY id",
            (order_id,),
        ).fetchall()
        return [
            LogEntry(order_id=row[0], sequence=row[1], event_type=row[2], outcome=row[3], detail=row[4])
            for row in rows
        ]

    # refund outbox

    def add_refund_request(self, request: RefundRequest) -> None:
        self._connection.execute(
            "INSERT INTO refund_requests (order_id, amount, reason) VALUES (?, ?, ?)",
            (request.order_id, request.amount, request.reason),
        )

    def refund_requests(self, order_id: str) -> list[RefundRequest]:
        rows: list[tuple[str, int, str]] = self._connection.execute(
            "SELECT order_id, amount, reason FROM refund_requests WHERE order_id = ? ORDER BY id", (order_id,)
        ).fetchall()
        return [RefundRequest(order_id=row[0], amount=row[1], reason=row[2]) for row in rows]
