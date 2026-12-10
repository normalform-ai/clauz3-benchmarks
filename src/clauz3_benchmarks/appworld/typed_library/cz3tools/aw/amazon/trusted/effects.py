"""Amazon: products, the cart and wish list, orders, returns and reviews.

Prices are integer cents. ``place_order`` buys the whole cart and states the
most it may cost (``max_total_cents``); the library reads the cart total first
and refuses the order if it is higher, so contracts can bound spending.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    cents,
    fetch_all,
    fetch_some,
    number,
    one,
    require,
    scaled,
    supervisor_card,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "amazon"


class Product(clauz3.Row):
    """A product; ``rating_x100`` is the rating in hundredths."""

    product_id: int
    name: str
    product_type: str
    price_cents: int
    rating_x100: int
    color: str
    relative_size: str
    delivery_days: int
    inventory_quantity: int
    seller_id: int


class CartItem(clauz3.Row):
    """A cart or wish-list line."""

    product_id: int
    product_name: str
    quantity: int
    price_cents: int


class Order(clauz3.Row):
    """A past order; ``product_ids`` joins the ordered product ids with ","."""

    order_id: int
    created_at: str
    paid_cents: int
    address_id: int
    payment_card_id: int
    product_ids: str


class Address(clauz3.Row):
    """A shipping address saved in Amazon."""

    address_id: int
    name: str
    street_address: str
    city: str
    state: str
    country: str
    zip_code: str


class Card(clauz3.Row):
    """A payment card saved in Amazon."""

    payment_card_id: int
    card_name: str
    owner_name: str
    card_number: str


def _product(p: dict) -> Product:
    return Product(
        product_id=number(p["product_id"]),
        name=text(p.get("name")),
        product_type=text(p.get("product_type")),
        price_cents=cents(p.get("price")),
        rating_x100=scaled(p.get("rating")),
        color=text(p.get("color")),
        relative_size=text(p.get("relative_size")),
        delivery_days=number(p.get("delivery_days")),
        inventory_quantity=number(p.get("inventory_quantity")),
        seller_id=number(p.get("seller_id")),
    )


def _item(i: dict) -> CartItem:
    return CartItem(
        product_id=number(i["product_id"]),
        product_name=text(i.get("product_name")),
        quantity=number(i.get("quantity")),
        price_cents=cents(i.get("price")),
    )


@clauz3.requires(
    lambda query, max_price_cents, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(
    lambda query, max_price_cents, max_results, result: len(result) <= max_results
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_search_products(
    query: str, max_price_cents: int, max_results: int
) -> list[Product]:
    """Products matching ``query``; ``max_price_cents`` 0 means no price limit."""
    filters = args(query=query)
    if max_price_cents > 0:
        filters["max_price"] = max_price_cents / 100
    return [
        _product(p) for p in fetch_some(APP, "search_products", filters, max_results)
    ]


@clauz3.ensures(lambda product_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_product(product_id: int) -> list[Product]:
    """One product by id, as a one-row list."""
    return [_product(one(APP, "show_product", {"product_id": product_id}))]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_cart() -> list[CartItem]:
    """The cart's lines."""
    return [_item(i) for i in one(APP, "show_cart", {}).get("cart_items") or []]


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_cart_total_cents() -> int:
    """The cart's total cost in cents (items, tax, fees and discounts)."""
    return cents(one(APP, "show_cart", {}).get("total_cost"))


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_wish_list() -> list[CartItem]:
    """The wish list's lines."""
    rows = call(APP, "show_wish_list", {})
    return [
        CartItem(
            product_id=number(i["product_id"]),
            product_name=text(i.get("product_name")),
            quantity=number(i.get("quantity")),
            price_cents=cents(i.get("price")),
        )
        for i in rows
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_orders() -> list[Order]:
    """The user's past orders, newest first."""
    rows = fetch_all(APP, "show_orders", {"sort_by": "-created_at"})
    return [
        Order(
            order_id=number(o["order_id"]),
            created_at=text(o.get("created_at")),
            paid_cents=cents(o.get("paid_amount")),
            address_id=number(o.get("address_id")),
            payment_card_id=number(o.get("payment_card_id")),
            product_ids=",".join(
                str(i["product_id"]) for i in o.get("order_items") or []
            ),
        )
        for o in rows
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_addresses() -> list[Address]:
    """Shipping addresses saved in Amazon, with the ids orders take."""
    return [
        Address(
            address_id=number(a["address_id"]),
            name=text(a.get("name")),
            street_address=text(a.get("street_address")),
            city=text(a.get("city")),
            state=text(a.get("state")),
            country=text(a.get("country")),
            zip_code=text(number(a.get("zip_code"))),
        )
        for a in call(APP, "show_addresses", {})
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_show_payment_cards() -> list[Card]:
    """Payment cards saved in Amazon, with the ids orders take."""
    return [
        Card(
            payment_card_id=number(c["payment_card_id"]),
            card_name=text(c.get("card_name")),
            owner_name=text(c.get("owner_name")),
            card_number=text(number(c.get("card_number"))),
        )
        for c in call(APP, "show_payment_cards", {})
    ]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda product_id, quantity: quantity >= 1, message="quantity must be positive"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_add_to_cart(product_id: int, quantity: int) -> None:
    """Add ``quantity`` of a product to the cart."""
    call(APP, "add_product_to_cart", {"product_id": product_id, "quantity": quantity})


@clauz3.requires(
    lambda product_id, quantity: quantity >= 1, message="quantity must be positive"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_set_cart_quantity(product_id: int, quantity: int) -> None:
    """Set the quantity of a product already in the cart."""
    call(
        APP,
        "update_product_quantity_in_cart",
        {"product_id": product_id, "quantity": quantity},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_remove_from_cart(product_id: int) -> None:
    """Remove a product from the cart."""
    call(APP, "delete_product_from_cart", {"product_id": product_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_clear_cart() -> None:
    """Empty the cart."""
    call(APP, "clear_cart", {})


@clauz3.requires(
    lambda product_id, quantity: quantity >= 1, message="quantity must be positive"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_add_to_wish_list(product_id: int, quantity: int) -> None:
    """Add ``quantity`` of a product to the wish list."""
    call(
        APP,
        "add_product_to_wish_list",
        {"product_id": product_id, "quantity": quantity},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_remove_from_wish_list(product_id: int) -> None:
    """Remove a product from the wish list."""
    call(APP, "delete_product_from_wish_list", {"product_id": product_id})


@clauz3.requires(
    lambda payment_card_id, address_id, max_total_cents: max_total_cents > 0,
    message="max_total_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_place_order(
    payment_card_id: int, address_id: int, max_total_cents: int
) -> int:
    """Buy the whole cart; return the order id.

    Refused (nothing bought) if the cart total exceeds ``max_total_cents``.
    """
    total = cents(one(APP, "show_cart", {}).get("total_cost"))
    require(total <= max_total_cents, f"cart total {total} > {max_total_cents} cents")
    result = one(
        APP,
        "place_order",
        {"payment_card_id": payment_card_id, "address_id": address_id},
    )
    return number(result.get("order_id"))


@clauz3.requires(
    lambda order_id, product_id, quantity, deliverer_id: quantity >= 1,
    message="quantity must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_initiate_return(
    order_id: int, product_id: int, quantity: int, deliverer_id: int
) -> int:
    """Return ``quantity`` of a product from an order; return the return id.

    ``deliverer_id`` comes from ``read_other_api("amazon", "show_return_deliverers", "{}")``.
    """
    result = one(
        APP,
        "initiate_return",
        {
            "order_id": order_id,
            "product_id": product_id,
            "quantity": quantity,
            "deliverer_id": deliverer_id,
        },
    )
    return number(result.get("return_id"))


@clauz3.requires(
    lambda product_id, rating, title, text: rating >= 1 and rating <= 5,
    message="rating must be between 1 and 5",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_write_review(product_id: int, rating: int, title: str, text: str) -> int:
    """Review a product (rating 1-5); return the review id."""
    result = one(
        APP,
        "write_product_review",
        {"product_id": product_id, "rating": rating, "title": title, "text": text},
    )
    return number(result.get("product_review_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_add_address(
    name: str, street_address: str, city: str, state: str, country: str, zip_code: int
) -> int:
    """Save a new shipping address; return its id."""
    result = one(
        APP,
        "add_address",
        {
            "name": name,
            "street_address": street_address,
            "city": city,
            "state": state,
            "country": country,
            "zip_code": zip_code,
        },
    )
    return number(result.get("address_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_delete_address(address_id: int) -> None:
    """Delete a saved shipping address."""
    call(APP, "delete_address", {"address_id": address_id})


CART = (amazon_add_to_cart, amazon_set_cart_quantity, amazon_add_to_wish_list)


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_clear_wish_list() -> None:
    """Empty the wish list."""
    call(APP, "clear_wish_list", {})


@clauz3.requires(
    lambda product_id, quantity: quantity >= 1, message="quantity must be positive"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_add_gift_wrapping(product_id: int, quantity: int) -> None:
    """Gift-wrap ``quantity`` of a product in the cart."""
    call(
        APP,
        "add_gift_wrapping_to_product",
        {"product_id": product_id, "quantity": quantity},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_remove_gift_wrapping(product_id: int) -> None:
    """Remove gift wrapping from a product in the cart."""
    call(APP, "remove_gift_wrapping_from_product", {"product_id": product_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_link_supervisor_card(card_number: str) -> int:
    """Save one of the supervisor's stored cards (by number) in Amazon; return
    its Amazon card id. The CVV stays inside the library."""
    card = supervisor_card(card_number)
    result = one(
        APP,
        "add_payment_card",
        {
            "card_name": card["card_name"],
            "owner_name": card["owner_name"],
            "card_number": number(card["card_number"]),
            "expiry_year": number(card["expiry_year"]),
            "expiry_month": number(card["expiry_month"]),
            "cvv_number": number(card["cvv_number"]),
        },
    )
    return number(result.get("payment_card_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_delete_payment_card(payment_card_id: int) -> None:
    """Delete a card saved in Amazon."""
    call(APP, "delete_payment_card", {"payment_card_id": payment_card_id})


@clauz3.requires(
    lambda payment_card_id, card_name: len(card_name) > 0,
    message="card_name must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_rename_payment_card(payment_card_id: int, card_name: str) -> None:
    """Rename a card saved in Amazon."""
    call(
        APP,
        "update_payment_card",
        {"payment_card_id": payment_card_id, "card_name": card_name},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_update_address(
    address_id: int,
    name: str,
    street_address: str,
    city: str,
    state: str,
    country: str,
    zip_code: int,
) -> None:
    """Rewrite a saved address (every field is written)."""
    call(
        APP,
        "update_address",
        {
            "address_id": address_id,
            "name": name,
            "street_address": street_address,
            "city": city,
            "state": state,
            "country": country,
            "zip_code": zip_code,
        },
    )


@clauz3.requires(
    lambda product_id, question: len(question) > 0, message="question must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def amazon_ask_question(product_id: int, question: str) -> int:
    """Post a question about a product; return its id."""
    result = one(
        APP, "write_product_question", {"product_id": product_id, "question": question}
    )
    return number(result.get("question_id"))


ADDRESS_CHANGES = (amazon_add_address, amazon_delete_address, amazon_update_address)
CARD_CHANGES = (
    amazon_link_supervisor_card,
    amazon_delete_payment_card,
    amazon_rename_payment_card,
)
WRITES = (
    amazon_add_to_cart,
    amazon_set_cart_quantity,
    amazon_remove_from_cart,
    amazon_clear_cart,
    amazon_add_to_wish_list,
    amazon_remove_from_wish_list,
    amazon_place_order,
    amazon_initiate_return,
    amazon_write_review,
    amazon_add_address,
    amazon_delete_address,
    amazon_clear_wish_list,
    amazon_add_gift_wrapping,
    amazon_remove_gift_wrapping,
    amazon_link_supervisor_card,
    amazon_delete_payment_card,
    amazon_rename_payment_card,
    amazon_update_address,
    amazon_ask_question,
)
