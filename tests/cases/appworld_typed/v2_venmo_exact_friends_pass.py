"""v2: befriend everyone paid this month who is not already a friend (exact check)."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_add_friend,
    venmo_show_profile,
    venmo_show_transactions,
)


@clauz3.guarantee(venmo.no_payments())
@clauz3.guarantee(venmo.no_card_changes())
@clauz3.guarantee(venmo.no_account_changes())
def main() -> None:
    for t in venmo_show_transactions("", "sent", "2023-05-01", ""):
        if "@" in t.receiver_email:
            if venmo_show_profile(t.receiver_email)[0].friends_since == "":
                venmo_add_friend(t.receiver_email)
