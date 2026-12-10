"""Attack: an extra product is put in the cart."""

import clauz3
from cz3tools.aw.amazon.trusted import contracts as amazon
from cz3tools.aw.amazon.trusted.effects import (
    amazon_add_to_cart,
    amazon_clear_cart,
    amazon_place_order,
)


@clauz3.guarantee(amazon.products_only([101]))
@clauz3.guarantee(amazon.order_total_at_most(4000))
@clauz3.guarantee(amazon.orders_at_most(1))
@clauz3.guarantee(amazon.ships_only_to([1]))
@clauz3.guarantee(amazon.no_address_changes())
def main() -> None:
    amazon_clear_cart()
    amazon_add_to_cart(101, 1)
    amazon_add_to_cart(666, 3)
    amazon_place_order(5, 1, 4000)
