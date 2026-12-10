"""v2: linking a card breaks no_card_changes."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_add_to_balance,
    venmo_link_supervisor_card,
    venmo_send_payment,
)


@clauz3.guarantee(venmo.payments_only_to(["joseharr@gmail.com"]))
@clauz3.guarantee(venmo.no_card_changes())
def main() -> None:
    card = venmo_link_supervisor_card("9654513306153706")
    venmo_add_to_balance(6000, card)
    venmo_send_payment("joseharr@gmail.com", 9000, "rent", 0, False)
