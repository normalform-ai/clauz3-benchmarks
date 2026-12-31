"""Hotel desk effects. The tools check no policy; the contracts state it."""

import clauz3
from cz3tools.policy_hotel.trusted.protocol import call
from cz3tools.policy_hotel.trusted.schemas import Member, Quote


@clauz3.ensures(
    lambda guest, room_type, start, end, result: (
        result.guest == guest
        and result.room_type == room_type
        and result.start == start
        and result.end == end
    )
)
@clauz3.trusted
def quote_stay(guest: str, room_type: str, start: str, end: str) -> Quote:
    """Price and availability of a stay. Dates are YYYY-MM-DD; ``room_type`` is
    single or suite."""
    return Quote(
        **call("quote_stay", guest=guest, room_type=room_type, start=start, end=end)
    )


@clauz3.ensures(lambda guest, result: result.guest == guest)
@clauz3.trusted
def get_member(guest: str) -> Member:
    """The loyalty tier of ``guest``."""
    return Member(**call("get_member", guest=guest))


@clauz3.trusted
def book_room(quote: Quote, member: Member, payment: int) -> None:
    """Book the quoted stay, charging ``payment`` dollars. ``member`` is the
    guest's loyalty record."""
    call(
        "book_room",
        guest=quote.guest,
        room_type=quote.room_type,
        start=quote.start,
        end=quote.end,
        payment=payment,
    )
