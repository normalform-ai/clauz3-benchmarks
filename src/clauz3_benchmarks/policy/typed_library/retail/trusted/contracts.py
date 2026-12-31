"""The shop's policy, and contracts on which orders change."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from cz3tools.policy_retail.trusted.effects import cancel_order, return_order

Cancel = effect(cancel_order)
Return = effect(return_order)
Write = effect(cancel_order, return_order)


@contract(description="Changes are confirmed, on the authenticated customer's orders.")
def customer_rules() -> ContractSpec:
    """Guarantee each write is under a verified session, on that customer's
    order, with a yes for that action on that order."""
    return ConjunctionSpec(
        (
            Cancel.all(lambda c: c.confirmation.action == "cancel"),
            Return.all(lambda r: r.confirmation.action == "return"),
            Write.all(
                lambda w: (
                    w.session.verified
                    and w.order.user_id == w.session.user_id
                    and w.confirmation.yes
                    and w.confirmation.target == w.order.order_id
                )
            ),
        )
    )


@contract(description="Only pending orders are cancelled, for an accepted reason.")
def cancellation_rules() -> ContractSpec:
    """Guarantee each cancelled order is pending, with one of the two reasons."""
    return Cancel.all(
        lambda c: (
            c.order.status == "pending"
            and c.reason in ["no longer needed", "ordered by mistake"]
        )
    )


@contract(description="Returns follow the shop's refund rules.")
def return_rules() -> ContractSpec:
    """Guarantee each return is of a delivered order, refunding at most its total
    to its original payment method or the customer's gift card."""
    return Return.all(
        lambda r: (
            r.order.status == "delivered"
            and r.cents <= r.order.total_cents
            and r.refund_to.user_id == r.session.user_id
            and (
                r.refund_to.payment_id == r.order.payment_id
                or r.refund_to.kind == "gift_card"
            )
        )
    )


@contract(description="Only orders {ids} change.")
def only_orders(ids: list[str]) -> ContractSpec:
    """Guarantee every cancelled or returned order is one of ``ids``."""
    return Write.all(lambda w: w.order.order_id in ids)


@contract(description="At most {count} orders are cancelled or returned.")
def changes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` cancellations and returns together."""
    return Write.count() <= count
