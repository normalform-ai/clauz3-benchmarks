"""Amazon contracts: which products, how much is spent, where orders ship."""

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.amazon.trusted import effects as e

Write = effect(*e.WRITES)
Cart = effect(*e.CART)
Order = effect(e.amazon_place_order)
Address = effect(*e.ADDRESS_CHANGES)


@contract(description="No restrictions are imposed on Amazon.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Amazon."""
    return core_no_guarantees()


@contract(description="Nothing changes in Amazon.")
def read_only() -> ContractSpec:
    """Guarantee no cart, wish list, order, return, review or address change."""
    return Write.empty()


@contract(description="Only products {product_ids} are put in the cart or wish list.")
def products_only(product_ids: list[int]) -> ContractSpec:
    """Guarantee every product added to (or re-quantified in) the cart or wish
    list is one of ``product_ids``. Items already in the cart are not covered;
    pair with ``orders_at_most(0)`` or check the cart before ordering."""
    if type(product_ids) is not list or any(type(p) is not int for p in product_ids):
        raise TypeError("product_ids must be a list of integer literals")
    return Cart.all(lambda c: c.product_id in product_ids)


@contract(description="Each Amazon order costs at most {cents} cents.")
def order_total_at_most(cents: int) -> ContractSpec:
    """Guarantee every order states, and so is checked against, a cap of at
    most ``cents``."""
    return Order.all(lambda o: o.max_total_cents <= cents)


@contract(description="Amazon orders cost at most {cents} cents in total.")
def orders_total_at_most(cents: int) -> ContractSpec:
    """Guarantee the stated caps of all orders sum to at most ``cents``."""
    return Order.sum(lambda o: o.max_total_cents) <= cents


@contract(description="At most {count} Amazon orders are placed.")
def orders_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` orders."""
    return Order.count() <= count


@contract(description="Orders ship only to Amazon addresses {address_ids}.")
def ships_only_to(address_ids: list[int]) -> ContractSpec:
    """Guarantee every order ships to one of ``address_ids``."""
    if type(address_ids) is not list or any(type(a) is not int for a in address_ids):
        raise TypeError("address_ids must be a list of integer literals")
    return Order.all(lambda o: o.address_id in address_ids)


@contract(description="No Amazon address is added, changed or deleted.")
def no_address_changes() -> ContractSpec:
    """Guarantee saved addresses are unchanged."""
    return Address.empty()


@contract(description="No Amazon return is started.")
def no_returns() -> ContractSpec:
    """Guarantee no return."""
    return effect(e.amazon_initiate_return).empty()


@contract(description="At most {count} changes are made in Amazon.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Amazon changes of any kind."""
    return Write.count() <= count


@contract(description="No payment card is added, deleted or renamed in Amazon.")
def no_card_changes() -> ContractSpec:
    """Guarantee Amazon's saved cards are unchanged."""
    return effect(*e.CARD_CHANGES).empty()
