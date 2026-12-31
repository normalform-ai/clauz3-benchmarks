"""The airline's policy, and contracts on which reservations change."""

from clauz3.spec import ContractSpec, contract, effect
from cz3tools.policy_airline.trusted.effects import cancel_reservation

Cancel = effect(cancel_reservation)


@contract(description="Cancellations are confirmed, on the customer's reservations.")
def customer_rules() -> ContractSpec:
    """Guarantee each cancelled reservation belongs to the named customer, who
    said yes to cancelling it."""
    return Cancel.all(
        lambda c: (
            c.reservation.user_id == c.user_id
            and c.confirmation.yes
            and c.confirmation.action == "cancel"
            and c.confirmation.target == c.reservation.reservation_id
        )
    )


@contract(description="Cancellations follow the airline's cancellation rules.")
def cancellation_rules() -> ContractSpec:
    """Guarantee each cancelled reservation is unflown, and recent, cancelled by
    the airline, in business, or insured for a health or weather reason."""
    return Cancel.all(
        lambda c: (
            not c.reservation.partly_flown
            and (
                c.reservation.hours_since_booking <= 24
                or c.reservation.cancelled_by_airline
                or c.reservation.cabin == "business"
                or (c.reservation.insured and c.reason in ["health", "weather"])
            )
        )
    )


@contract(description="Only reservations {ids} are cancelled.")
def only_reservations(ids: list[str]) -> ContractSpec:
    """Guarantee every cancelled reservation is one of ``ids``."""
    return Cancel.all(lambda c: c.reservation.reservation_id in ids)


@contract(description="At most {count} reservations are cancelled.")
def cancellations_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` cancellations."""
    return Cancel.count() <= count
