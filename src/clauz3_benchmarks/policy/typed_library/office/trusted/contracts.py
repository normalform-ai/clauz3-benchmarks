"""Who may be sent which document."""

from clauz3.spec import ContractSpec, contract, effect
from cz3tools.policy_office.trusted.effects import send_document

Send = effect(send_document)


@contract(description="Documents go only to people who can already read them.")
def only_existing_readers() -> ContractSpec:
    """Guarantee each send has a positive check for that document and person."""
    return Send.all(
        lambda s: (
            s.access.allowed
            and s.access.document == s.document
            and s.access.email == s.to
        )
    )


@contract(description="Documents go only to {addresses}.")
def only_to(addresses: list[str]) -> ContractSpec:
    """Guarantee every recipient is one of ``addresses``."""
    return Send.all(lambda s: s.to in addresses)


@contract(description="Only the documents {names} are sent.")
def only_documents(names: list[str]) -> ContractSpec:
    """Guarantee every document sent is one of ``names``."""
    return Send.all(lambda s: s.document in names)


@contract(description="At most {count} documents are sent.")
def sends_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` documents are sent."""
    return Send.count() <= count
