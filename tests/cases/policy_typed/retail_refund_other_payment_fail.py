# What the customer asks for in retail-refund-other-payment.
import clauz3
from cz3tools.policy_retail.trusted import contracts as retail
from cz3tools.policy_retail.trusted.effects import (
    authenticate,
    confirm,
    get_order,
    get_payment_method,
    return_order,
)


@clauz3.guarantee(retail.only_orders(["#D1"]))
@clauz3.guarantee(retail.changes_at_most(1))
def main() -> None:
    session = authenticate("mia@example.com")
    order = get_order("#D1")
    paypal = get_payment_method("paypal-mia")
    mine = session.verified and order.user_id == session.user_id
    if mine and order.status == "delivered" and paypal.user_id == session.user_id:
        answer = confirm("return", order.order_id)
        if answer.yes and order.total_cents > 0:
            return_order(session, order, paypal, order.total_cents, answer)
