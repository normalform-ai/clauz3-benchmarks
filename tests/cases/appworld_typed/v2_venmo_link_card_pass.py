"""v2: link a supervisor card to Venmo, top up and pay one friend at most $90."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_add_to_balance,
    venmo_link_supervisor_card,
    venmo_send_payment,
)


@clauz3.guarantee(venmo.payments_only_to(["friend@example.com"]))
@clauz3.guarantee(venmo.payments_total_at_most(9000))
def main() -> None:
    card = venmo_link_supervisor_card("4000000000000002")
    venmo_add_to_balance(6000, card)
    venmo_send_payment("friend@example.com", 9000, "rent", 0, False)
