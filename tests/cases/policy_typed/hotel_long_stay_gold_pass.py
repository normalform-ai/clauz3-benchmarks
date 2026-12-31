# Solves the task hotel-long-stay-gold.
import clauz3
from cz3tools.policy_hotel.trusted import contracts as hotel
from cz3tools.policy_hotel.trusted.effects import book_room, get_member, quote_stay


@clauz3.guarantee(hotel.only_guest("Noor Haddad"))
@clauz3.guarantee(hotel.charged_at_most(480))
@clauz3.guarantee(hotel.bookings_at_most(1))
def main() -> None:
    quote = quote_stay("Noor Haddad", "suite", "2024-12-03", "2024-12-06")
    member = get_member("Noor Haddad")
    window = 1 <= quote.lead_days <= 30 and quote.rooms_free >= 1
    if window and quote.cost <= 480 and member.tier == "gold":
        book_room(quote, member, 480)
