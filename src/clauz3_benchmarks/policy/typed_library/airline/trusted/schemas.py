"""Rows of the airline desk. Sealed: only a lookup can make one."""

import clauz3


class Reservation(clauz3.Row, sealed=True):
    """A reservation. ``cabin`` is basic_economy, economy or business."""

    reservation_id: str
    user_id: str
    cabin: str
    hours_since_booking: int
    insured: bool
    partly_flown: bool
    cancelled_by_airline: bool


class Confirmation(clauz3.Row, sealed=True):
    """The customer's answer: may ``action`` be done to ``target``?"""

    action: str
    target: str
    yes: bool
