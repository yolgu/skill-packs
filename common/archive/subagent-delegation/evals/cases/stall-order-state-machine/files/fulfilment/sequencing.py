"""Per-order ordering of events by their producer-assigned sequence number.

Events for one order must be applied in sequence order. An event that arrives
ahead of its turn waits in `pending_events` until the gap before it is filled.
"""

import logging
from enum import StrEnum

from fulfilment.events import Event
from fulfilment.projection import Order
from fulfilment.store import OrderStore

logger: logging.Logger = logging.getLogger("fulfilment.sequencing")


class Arrival(StrEnum):
    IN_TURN = "in_turn"
    EARLY = "early"
    STALE = "stale"


def classify(order: Order, event: Event) -> Arrival:
    if event.sequence < order.next_sequence:
        return Arrival.STALE
    if event.sequence > order.next_sequence:
        return Arrival.EARLY
    return Arrival.IN_TURN


class ReorderBuffer:
    def __init__(self, store: OrderStore, gap_skip_after: int) -> None:
        self._store: OrderStore = store
        self._gap_skip_after: int = gap_skip_after

    def hold(self, order: Order, event: Event) -> None:
        self._store.add_pending(event)
        logger.debug(
            "holding order=%s seq=%d type=%s waiting_for=%d",
            event.order_id,
            event.sequence,
            event.event_type.value,
            order.next_sequence,
        )

    def take_next(self, order: Order) -> Event | None:
        """Remove and return the pending event that may be applied next, if any."""
        waiting: list[Event] = self._store.pending_events(order.order_id)
        if not waiting:
            return None
        earliest: Event = waiting[0]
        if earliest.sequence == order.next_sequence:
            self._store.remove_pending(earliest)
            return earliest
        if self._gap_skip_after and len(waiting) >= self._gap_skip_after:
            logger.warning(
                "gap skipped order=%s missing_seq=%d..%d buffered=%d state=%s",
                order.order_id,
                order.next_sequence,
                earliest.sequence - 1,
                len(waiting),
                order.state.value,
            )
            self._store.remove_pending(earliest)
            return earliest
        return None
