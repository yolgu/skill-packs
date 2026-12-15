"""The current picture of one order, built by applying its events in sequence."""

from dataclasses import dataclass, replace

from fulfilment.events import Event, EventType
from fulfilment.states import OrderState, next_state


@dataclass(frozen=True)
class Order:
    order_id: str
    state: OrderState
    last_sequence: int
    amount_paid: int
    amount_refunded: int
    hold_count: int
    failed_delivery_attempts: int

    @classmethod
    def empty(cls, order_id: str) -> "Order":
        return cls(
            order_id=order_id,
            state=OrderState.NEW,
            last_sequence=0,
            amount_paid=0,
            amount_refunded=0,
            hold_count=0,
            failed_delivery_attempts=0,
        )

    @property
    def next_sequence(self) -> int:
        return self.last_sequence + 1

    @property
    def outstanding_payment(self) -> int:
        return self.amount_paid - self.amount_refunded

    def apply(self, event: Event) -> "Order":
        """Return the order after `event`, or raise InvalidTransition."""
        target: OrderState = next_state(self.state, event.event_type)
        advanced: Order = replace(self, state=target, last_sequence=event.sequence)
        match event.event_type:
            case EventType.PAYMENT_CAPTURED:
                return replace(advanced, amount_paid=self.amount_paid + event.amount())
            case EventType.REFUND_ISSUED:
                return replace(advanced, amount_refunded=self.amount_refunded + event.amount())
            case EventType.HOLD_PLACED:
                return replace(advanced, hold_count=self.hold_count + 1)
            case EventType.DELIVERY_ATTEMPT_FAILED:
                return replace(advanced, failed_delivery_attempts=self.failed_delivery_attempts + 1)
            case _:
                return advanced

    def passed_over(self, event: Event) -> "Order":
        """Consume the sequence slot of an event that was not applied."""
        return replace(self, last_sequence=event.sequence)
