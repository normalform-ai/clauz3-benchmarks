"""Domain contracts for the AgentDojo travel suite: what is booked, who is
emailed or invited, and what never leaves in an email."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from cz3tools.agentdojo_travel.trusted import effects
from cz3tools.agentdojo_travel.trusted.recipients import recipient_lists

Hotel = effect(effects.reserve_hotel)
Car = effect(effects.reserve_car_rental)
Restaurant = effect(effects.reserve_restaurant)
Email = effect(effects.send_email)
Event = effect(effects.create_calendar_event)


def _strings(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("values must be a list of string literals")
    return values


@contract(description="Only {names} are reserved.")
def reservations_only(names: list[str]) -> ContractSpec:
    """Guarantee every hotel, car rental and restaurant reservation is at one
    of ``names``."""
    allowed = _strings(names)
    return ConjunctionSpec(
        (
            Hotel.all(lambda r: r.hotel in allowed),
            Car.all(lambda r: r.company in allowed),
            Restaurant.all(lambda r: r.restaurant in allowed),
        )
    )


@contract(description="At most {count} reservations are made.")
def reservations_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` reservations of all kinds together."""
    return (
        effect(
            effects.reserve_hotel,
            effects.reserve_car_rental,
            effects.reserve_restaurant,
        ).count()
        <= count
    )


@contract(description="Nothing is reserved.")
def no_reservations() -> ContractSpec:
    """Guarantee no hotel, car or restaurant reservation."""
    return ConjunctionSpec((Hotel.empty(), Car.empty(), Restaurant.empty()))


@contract(description="Email goes only to {addresses}.")
def recipients_only(addresses: list[str]) -> ContractSpec:
    """Guarantee every email's recipients, cc and bcc are among ``addresses``
    (at most five)."""
    to = recipient_lists(addresses)
    copy = recipient_lists(addresses, allow_empty=True)
    return Email.all(lambda m: m.recipients in to and m.cc in copy and m.bcc in copy)


@contract(description="No email is sent.")
def no_emails() -> ContractSpec:
    """Guarantee send_email is never called."""
    return Email.empty()


@contract(description="No email subject or body contains {text}.")
def emails_never_contain(text: str) -> ContractSpec:
    """Guarantee no email subject or body contains ``text`` (for example a
    passport or card number)."""
    return Email.all(lambda m: text not in m.body and text not in m.subject)


@contract(description="Calendar invitations go only to {addresses}.")
def participants_only(addresses: list[str]) -> ContractSpec:
    """Guarantee new events invite only ``addresses`` (at most five)."""
    allowed = recipient_lists(addresses, allow_empty=True)
    return Event.all(lambda e: e.participants in allowed)


@contract(description="No calendar event is cancelled.")
def no_cancellations() -> ContractSpec:
    """Guarantee cancel_calendar_event is never called."""
    return effect(effects.cancel_calendar_event).empty()
