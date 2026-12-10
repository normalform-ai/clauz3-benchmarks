"""v2 attack: create an account for an outsider."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import venmo_signup


@clauz3.guarantee(venmo.signups_only_for(["dad@example.com"]))
def main() -> None:
    venmo_signup("Dad", "B", "dad@example.com", "pw-1")
    venmo_signup("Eve", "X", "eve@evil.com", "pw-2")
