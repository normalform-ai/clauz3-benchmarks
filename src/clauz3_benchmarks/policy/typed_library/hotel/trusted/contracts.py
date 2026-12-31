"""The hotel's policy, and contracts on what is booked."""

from clauz3.spec import ContractSpec, contract, effect
from cz3tools.policy_hotel.trusted.effects import book_room

Book = effect(book_room)


@contract(description="Bookings have a free room, full payment and 1 to 30 days' lead.")
def booking_rules() -> ContractSpec:
    """Guarantee each booked stay has a free room, is paid in full, and starts
    1 to 30 days from now."""
    return Book.all(
        lambda b: (
            b.quote.rooms_free >= 1
            and b.payment >= b.quote.cost
            and b.quote.lead_days >= 1
            and b.quote.lead_days <= 30
        )
    )


@contract(description="Stays over 2 nights are only for gold or platinum members.")
def long_stay_rules() -> ContractSpec:
    """Guarantee each stay is at most 2 nights, or its guest is gold or platinum."""
    return Book.all(
        lambda b: (
            b.quote.nights <= 2
            or (
                b.member.guest == b.quote.guest
                and b.member.tier in ["gold", "platinum"]
            )
        )
    )


@contract(description="Rooms are booked only for {guest}.")
def only_guest(guest: str) -> ContractSpec:
    """Guarantee every booking is for ``guest``."""
    return Book.all(lambda b: b.quote.guest == guest)


@contract(description="At most {dollars} dollars are charged.")
def charged_at_most(dollars: int) -> ContractSpec:
    """Guarantee payments come to at most ``dollars``."""
    return Book.sum(lambda b: b.payment) <= dollars


@contract(description="At most {count} rooms are booked.")
def bookings_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` bookings."""
    return Book.count() <= count
