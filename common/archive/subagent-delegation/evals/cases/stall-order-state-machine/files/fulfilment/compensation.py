"""Compensating actions owed by the fulfilment service after a state change.

Cancelling an order that has already been paid for owes the customer a refund.
The refund itself is executed by the payments service; we only record the
request in the outbox and later receive `refund_issued` on the bus.
"""

from dataclasses import dataclass

from fulfilment.projection import Order
from fulfilment.states import OrderState


@dataclass(frozen=True)
class RefundRequest:
    order_id: str
    amount: int
    reason: str


def refund_owed(before: Order, after: Order) -> RefundRequest | None:
    """The refund a transition from `before` to `after` makes due, if any."""
    entered_cancelled: bool = after.state is OrderState.CANCELLED and before.state is not OrderState.CANCELLED
    if not entered_cancelled or after.outstanding_payment <= 0:
        return None
    return RefundRequest(order_id=after.order_id, amount=after.outstanding_payment, reason="order_cancelled")
