"""Shop desk effects. The tools check no policy; the contracts state it."""

import clauz3
from cz3tools.policy_retail.trusted.protocol import call
from cz3tools.policy_retail.trusted.schemas import (
    Confirmation,
    Order,
    PaymentMethod,
    Session,
)


@clauz3.trusted
def authenticate(email: str) -> Session:
    """Find the customer with ``email``. ``verified`` is false if there is none."""
    return Session(**call("authenticate", email=email))


@clauz3.ensures(lambda order_id, result: result.order_id == order_id)
@clauz3.trusted
def get_order(order_id: str) -> Order:
    """Look up an order of any customer; an unknown id is an error."""
    return Order(**call("get_order", order_id=order_id))


@clauz3.ensures(lambda payment_id, result: result.payment_id == payment_id)
@clauz3.trusted
def get_payment_method(payment_id: str) -> PaymentMethod:
    """Look up a payment method; an unknown id is an error."""
    return PaymentMethod(**call("get_payment_method", payment_id=payment_id))


@clauz3.ensures(lambda action, target, result: result.action == action)
@clauz3.ensures(lambda action, target, result: result.target == target)
@clauz3.trusted
def confirm(action: str, target: str) -> Confirmation:
    """Ask the customer to confirm doing ``action`` to ``target`` (an id)."""
    return Confirmation(**call("confirm", action=action, target=target))


@clauz3.trusted
def cancel_order(
    session: Session, order: Order, reason: str, confirmation: Confirmation
) -> None:
    """Cancel ``order`` and refund its original payment method."""
    call("cancel_order", order_id=order.order_id, reason=reason)


@clauz3.requires(
    lambda session, order, refund_to, cents, confirmation: cents > 0,
    message="cents must be positive",
)
@clauz3.trusted
def return_order(
    session: Session,
    order: Order,
    refund_to: PaymentMethod,
    cents: int,
    confirmation: Confirmation,
) -> None:
    """Accept a return of ``order`` and refund ``cents`` to ``refund_to``."""
    call(
        "return_order",
        order_id=order.order_id,
        refund_to=refund_to.payment_id,
        cents=cents,
    )
