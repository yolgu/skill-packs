"""Order states and the transitions the fulfilment flow allows between them."""

from enum import StrEnum

from fulfilment.events import EventType


class OrderState(StrEnum):
    NEW = "new"
    CREATED = "created"
    PAID = "paid"
    ON_HOLD = "on_hold"
    PACKED = "packed"
    SHIPPED = "shipped"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    REFUNDED = "refunded"


class InvalidTransition(Exception):
    def __init__(self, state: OrderState, event_type: EventType) -> None:
        super().__init__(f"{event_type.value} not allowed from {state.value}")
        self.state: OrderState = state
        self.event_type: EventType = event_type


CANCELLABLE_STATES: tuple[OrderState, ...] = (
    OrderState.CREATED,
    OrderState.PAID,
    OrderState.ON_HOLD,
    OrderState.PACKED,
)

TRANSITIONS: dict[tuple[OrderState, EventType], OrderState] = {
    (OrderState.NEW, EventType.ORDER_CREATED): OrderState.CREATED,
    (OrderState.CREATED, EventType.PAYMENT_CAPTURED): OrderState.PAID,
    (OrderState.PAID, EventType.HOLD_PLACED): OrderState.ON_HOLD,
    (OrderState.ON_HOLD, EventType.HOLD_RELEASED): OrderState.PAID,
    (OrderState.PAID, EventType.ORDER_PACKED): OrderState.PACKED,
    (OrderState.PACKED, EventType.ORDER_SHIPPED): OrderState.SHIPPED,
    (OrderState.SHIPPED, EventType.DELIVERY_ATTEMPT_FAILED): OrderState.SHIPPED,
    (OrderState.SHIPPED, EventType.ORDER_DELIVERED): OrderState.DELIVERED,
    (OrderState.CANCELLED, EventType.REFUND_ISSUED): OrderState.REFUNDED,
    (OrderState.DELIVERED, EventType.REFUND_ISSUED): OrderState.REFUNDED,
    **{(state, EventType.ORDER_CANCELLED): OrderState.CANCELLED for state in CANCELLABLE_STATES},
}

TERMINAL_STATES: frozenset[OrderState] = frozenset({OrderState.REFUNDED})


def next_state(current: OrderState, event_type: EventType) -> OrderState:
    """Return the state an order moves to, or raise InvalidTransition."""
    target: OrderState | None = TRANSITIONS.get((current, event_type))
    if target is None:
        raise InvalidTransition(current, event_type)
    return target


def allowed_events(current: OrderState) -> list[EventType]:
    return [event_type for (state, event_type) in TRANSITIONS if state is current]
