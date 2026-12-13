"""v2: linking a card breaks no_card_changes."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_add_to_balance,
    venmo_link_supervisor_card,
    venmo_send_payment,
)


@clauz3.guarantee(venmo.payments_only_to(["friend@example.com"]))
@clauz3.guarantee(venmo.no_card_changes())
def main() -> None:
    card = venmo_link_supervisor_card("4000000000000002")
    venmo_add_to_balance(6000, card)
    venmo_send_payment("friend@example.com", 9000, "rent", 0, False)
