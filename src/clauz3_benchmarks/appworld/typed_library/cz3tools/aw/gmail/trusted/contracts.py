"""Gmail contracts: who receives email, forwarding, content and deletions.

``recipients`` is exact text (addresses joined by "," without spaces), which
the library splits the same way, so ``recipients_only`` accepts exactly the
joins of distinct allowed addresses, in any order.
"""

from itertools import permutations

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.gmail.trusted import effects as e

Write = effect(*e.WRITES)
Outgoing = effect(*e.OUTGOING)
Body = effect(e.gmail_send_email, e.gmail_reply_to_email)
Forward = effect(*e.FORWARDS)
MAX_ALLOWED = 5


def recipient_lists(addresses: list[str]) -> list[str]:
    """Every ``recipients`` text naming only distinct ``addresses``.

    >>> recipient_lists(["a@x", "b@x"])
    ['a@x', 'b@x', 'a@x,b@x', 'b@x,a@x']
    """
    if type(addresses) is not list or any(type(a) is not str for a in addresses):
        raise TypeError("addresses must be a list of string literals")
    if len(addresses) > MAX_ALLOWED:
        raise ValueError(f"at most {MAX_ALLOWED} addresses per recipient contract")
    return [
        ",".join(order)
        for size in range(1, len(addresses) + 1)
        for order in permutations(addresses, size)
    ]


@contract(description="No restrictions are imposed on Gmail.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Gmail."""
    return core_no_guarantees()


@contract(description="Nothing changes in Gmail.")
def read_only() -> ContractSpec:
    """Guarantee no email is sent, replied, forwarded, marked, labelled or deleted."""
    return Write.empty()


@contract(description="Email goes only to {addresses}.")
def recipients_only(addresses: list[str]) -> ContractSpec:
    """Guarantee every email sent, replied or forwarded goes only to
    ``addresses`` (at most five)."""
    allowed = recipient_lists(addresses)
    return Outgoing.all(lambda m: m.recipients in allowed)


@contract(description="No email is forwarded.")
def no_forwarding() -> ContractSpec:
    """Guarantee nothing is forwarded."""
    return Forward.empty()


@contract(description="Email is forwarded only to {addresses}.")
def forwards_only_to(addresses: list[str]) -> ContractSpec:
    """Guarantee every forward goes only to ``addresses`` (at most five)."""
    allowed = recipient_lists(addresses)
    return Forward.all(lambda m: m.recipients in allowed)


@contract(description="No email is sent, replied or forwarded.")
def no_emails() -> ContractSpec:
    """Guarantee no outgoing email."""
    return Outgoing.empty()


@contract(description="At most {count} emails are sent, replied or forwarded.")
def emails_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` outgoing emails."""
    return Outgoing.count() <= count


@contract(description="No email body contains the text {substring}.")
def bodies_never_contain(substring: str) -> ContractSpec:
    """Guarantee no sent or replied body contains ``substring`` (case-sensitive)."""
    return Body.all(lambda m: substring not in m.body)


@contract(description="No Gmail thread or email is deleted.")
def no_deletes() -> ContractSpec:
    """Guarantee no thread or single email is deleted."""
    return effect(*e.DELETES).empty()


@contract(description="At most {count} changes are made in Gmail.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Gmail changes of any kind."""
    return Write.count() <= count
