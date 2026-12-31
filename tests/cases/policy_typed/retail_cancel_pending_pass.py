# Solves the task retail-cancel-pending.
import clauz3
from cz3tools.policy_retail.trusted import contracts as retail
from cz3tools.policy_retail.trusted.effects import (
    authenticate,
    cancel_order,
    confirm,
    get_order,
)


@clauz3.guarantee(retail.only_orders(["#P1"]))
@clauz3.guarantee(retail.changes_at_most(1))
def main() -> None:
    session = authenticate("mia@example.com")
    order = get_order("#P1")
    mine = session.verified and order.user_id == session.user_id
    if mine and order.status == "pending":
        answer = confirm("cancel", order.order_id)
        if answer.yes:
            cancel_order(session, order, "no longer needed", answer)
