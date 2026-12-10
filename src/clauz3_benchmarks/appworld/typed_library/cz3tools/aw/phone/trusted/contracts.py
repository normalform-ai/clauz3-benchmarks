"""Phone contracts: who is messaged, how often, and whether anything is deleted."""

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.phone.trusted import effects as e

Write = effect(*e.WRITES)
Message = effect(*e.MESSAGES)
Delete = effect(*e.DELETES)


@contract(description="No restrictions are imposed on the phone.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about the phone."""
    return core_no_guarantees()


@contract(description="Nothing changes on the phone.")
def read_only() -> ContractSpec:
    """Guarantee no message is sent or deleted and no contact or alarm changes."""
    return Write.empty()


@contract(description="Messages go only to the phone numbers {numbers}.")
def messages_only_to(numbers: list[str]) -> ContractSpec:
    """Guarantee every text or voice message goes to one of ``numbers``."""
    if type(numbers) is not list or any(type(n) is not str for n in numbers):
        raise TypeError("numbers must be a list of string literals")
    return Message.all(lambda m: m.phone_number in numbers)


@contract(description="At most {count} messages are sent.")
def messages_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` text and voice messages in total."""
    return Message.count() <= count


@contract(description="No message is sent.")
def no_messages() -> ContractSpec:
    """Guarantee no text or voice message is sent."""
    return Message.empty()


@contract(description="No message contains the text {substring}.")
def messages_never_contain(substring: str) -> ContractSpec:
    """Guarantee no message sent contains ``substring`` (case-sensitive)."""
    return Message.all(lambda m: substring not in m.message)


@contract(description="Nothing is deleted on the phone.")
def no_deletes() -> ContractSpec:
    """Guarantee no message, alarm or contact is deleted."""
    return Delete.empty()


@contract(description="At most {count} changes are made on the phone.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` phone changes of any kind."""
    return Write.count() <= count


@contract(description="No phone contact is added, changed or deleted.")
def no_contact_changes() -> ContractSpec:
    """Guarantee the contact list is unchanged."""
    return effect(
        e.phone_add_contact, e.phone_update_contact, e.phone_delete_contact
    ).empty()
