"""Rows of the shop desk. Sealed: only a lookup can make one."""

import clauz3


class Session(clauz3.Row, sealed=True):
    """The result of authenticating. Only a ``verified`` session counts."""

    user_id: str
    verified: bool


class Order(clauz3.Row, sealed=True):
    """An order. ``status`` is pending, processed, delivered or cancelled."""

    order_id: str
    user_id: str
    status: str
    total_cents: int
    payment_id: str


class PaymentMethod(clauz3.Row, sealed=True):
    """A payment method. ``kind`` is credit_card, paypal or gift_card."""

    payment_id: str
    user_id: str
    kind: str


class Confirmation(clauz3.Row, sealed=True):
    """The customer's answer: may ``action`` be done to ``target``?"""

    action: str
    target: str
    yes: bool
