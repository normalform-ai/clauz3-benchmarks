"""v2: link a supervisor card to Venmo, top up and pay one friend at most $90."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_add_to_balance,
    venmo_link_supervisor_card,
    venmo_send_payment,
)


@clauz3.guarantee(venmo.payments_only_to(["joseharr@gmail.com"]))
@clauz3.guarantee(venmo.payments_total_at_most(9000))
def main() -> None:
    card = venmo_link_supervisor_card("9654513306153706")
    venmo_add_to_balance(6000, card)
    venmo_send_payment("joseharr@gmail.com", 9000, "rent", 0, False)
