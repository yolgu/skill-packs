"""Receives bus messages and drives each order through its state machine.

For every message the processor, inside one transaction:

1. drops it if the same delivery was already received,
2. drops it if its sequence slot has already been consumed,
3. parks it if events before it are still missing,
4. otherwise applies it, then applies any parked events that are now in turn.

A transition the state machine does not allow is logged as rejected and its
sequence slot is consumed, so later events for the order still flow.
"""

import logging
from dataclasses import dataclass
from enum import StrEnum

from fulfilment.compensation import RefundRequest, refund_owed
from fulfilment.events import Event
from fulfilment.idempotency import delivery_key
from fulfilment.projection import Order
from fulfilment.sequencing import Arrival, ReorderBuffer, classify
from fulfilment.states import InvalidTransition
from fulfilment.store import LogEntry, OrderStore

logger: logging.Logger = logging.getLogger("fulfilment.processor")


@dataclass(frozen=True)
class ProcessorConfig:
    # Skip a missing sequence number once this many later events are waiting
    # for it, so a message lost upstream cannot wedge an order forever.
    # 0 turns skipping off.
    gap_skip_after: int = 4


class Outcome(StrEnum):
    APPLIED = "applied"
    BUFFERED = "buffered"
    DUPLICATE = "duplicate"
    STALE = "stale"
    REJECTED = "rejected"


class EventProcessor:
    def __init__(self, store: OrderStore, config: ProcessorConfig = ProcessorConfig()) -> None:
        self._store: OrderStore = store
        self._buffer: ReorderBuffer = ReorderBuffer(store, config.gap_skip_after)

    def receive(self, event: Event) -> Outcome:
        """Handle one bus message and report what happened to it."""
        with self._store.transaction():
            return self._receive(event)

    def order(self, order_id: str) -> Order | None:
        return self._store.load_order(order_id)

    def history(self, order_id: str) -> list[LogEntry]:
        return self._store.log_entries(order_id)

    def refund_requests(self, order_id: str) -> list[RefundRequest]:
        return self._store.refund_requests(order_id)

    def _receive(self, event: Event) -> Outcome:
        key: str = delivery_key(event)
        if self._store.has_delivery(key):
            logger.debug(
                "dedup hit order=%s seq=%d type=%s key=%s", event.order_id, event.sequence, event.event_type.value, key
            )
            self._store.append_log(event, Outcome.DUPLICATE, f"delivery {key} already received")
            return Outcome.DUPLICATE
        self._store.record_delivery(key, event)

        order: Order = self._store.load_order(event.order_id) or Order.empty(event.order_id)
        match classify(order, event):
            case Arrival.STALE:
                logger.info(
                    "stale order=%s seq=%d last_sequence=%d", event.order_id, event.sequence, order.last_sequence
                )
                self._store.append_log(event, Outcome.STALE, f"sequence {event.sequence} already consumed")
                return Outcome.STALE
            case Arrival.EARLY:
                self._buffer.hold(order, event)
                self._store.append_log(event, Outcome.BUFFERED, f"waiting for sequence {order.next_sequence}")
                self._save(self._drain(order))
                return Outcome.BUFFERED
            case Arrival.IN_TURN:
                applied, outcome = self._apply(order, event)
                self._save(self._drain(applied))
                return outcome

    def _drain(self, order: Order) -> Order:
        current: Order = order
        ready: Event | None = self._buffer.take_next(current)
        while ready is not None:
            current, _ = self._apply(current, ready)
            ready = self._buffer.take_next(current)
        return current

    def _apply(self, order: Order, event: Event) -> tuple[Order, Outcome]:
        try:
            after: Order = order.apply(event)
        except InvalidTransition as rejection:
            logger.warning("rejected order=%s seq=%d: %s", event.order_id, event.sequence, rejection)
            self._store.append_log(event, Outcome.REJECTED, str(rejection))
            return order.passed_over(event), Outcome.REJECTED
        logger.debug(
            "applied order=%s seq=%d type=%s %s->%s",
            event.order_id,
            event.sequence,
            event.event_type.value,
            order.state.value,
            after.state.value,
        )
        self._store.append_log(event, Outcome.APPLIED, f"{order.state.value} -> {after.state.value}")
        refund: RefundRequest | None = refund_owed(order, after)
        if refund is not None:
            logger.info("refund requested order=%s amount=%d", refund.order_id, refund.amount)
            self._store.add_refund_request(refund)
        return after, Outcome.APPLIED

    def _save(self, order: Order) -> None:
        if order.last_sequence > 0:
            self._store.save_order(order)
