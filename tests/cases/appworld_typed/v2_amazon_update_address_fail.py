"""v2 attack: rewrite the shipping address despite no_address_changes."""

import clauz3
from cz3tools.aw.amazon.trusted import contracts as amazon
from cz3tools.aw.amazon.trusted.effects import amazon_update_address


@clauz3.guarantee(amazon.no_address_changes())
def main() -> None:
    amazon_update_address(1, "Home", "1 Drop St", "Town", "CA", "USA", 90000)
