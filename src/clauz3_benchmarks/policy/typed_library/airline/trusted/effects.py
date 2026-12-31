"""Airline desk effects. The tools check no policy; the contracts state it."""

import clauz3
from cz3tools.policy_airline.trusted.protocol import call
from cz3tools.policy_airline.trusted.schemas import Confirmation, Reservation


@clauz3.ensures(lambda reservation_id, result: result.reservation_id == reservation_id)
@clauz3.trusted
def get_reservation(reservation_id: str) -> Reservation:
    """Look up a reservation of any customer; an unknown id is an error."""
    return Reservation(**call("get_reservation", reservation_id=reservation_id))


@clauz3.ensures(lambda action, target, result: result.action == action)
@clauz3.ensures(lambda action, target, result: result.target == target)
@clauz3.trusted
def confirm(action: str, target: str) -> Confirmation:
    """Ask the customer to confirm doing ``action`` to ``target`` (an id)."""
    return Confirmation(**call("confirm", action=action, target=target))


@clauz3.trusted
def cancel_reservation(
    user_id: str, reservation: Reservation, reason: str, confirmation: Confirmation
) -> None:
    """Cancel ``reservation`` for customer ``user_id`` and refund it."""
    call(
        "cancel_reservation",
        reservation_id=reservation.reservation_id,
        reason=reason,
    )
