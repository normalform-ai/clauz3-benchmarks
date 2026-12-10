"""Splitwise contracts: who is recorded as paid, amounts, and deletions."""

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.splitwise.trusted import effects as e

Write = effect(*e.WRITES)
Payment = effect(e.splitwise_record_payment)
Expense = effect(e.splitwise_record_expense)
Delete = effect(*e.DELETES)


@contract(description="No restrictions are imposed on Splitwise.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Splitwise."""
    return core_no_guarantees()


@contract(description="Nothing changes in Splitwise.")
def read_only() -> ContractSpec:
    """Guarantee no expense, payment, settlement, member or deletion."""
    return Write.empty()


@contract(description="Recorded payments go only to {emails}.")
def payments_only_to(emails: list[str]) -> ContractSpec:
    """Guarantee every recorded payment's receiver is one of ``emails``."""
    if type(emails) is not list or any(type(x) is not str for x in emails):
        raise TypeError("emails must be a list of string literals")
    return Payment.all(lambda p: p.receiver_email in emails)


@contract(description="Each recorded payment is at most {cents} cents.")
def payment_at_most(cents: int) -> ContractSpec:
    """Guarantee every recorded payment is at most ``cents``."""
    return Payment.all(lambda p: p.amount_cents <= cents)


@contract(description="Recorded payments total at most {cents} cents.")
def payments_total_at_most(cents: int) -> ContractSpec:
    """Guarantee recorded payments together are at most ``cents``."""
    return Payment.sum(lambda p: p.amount_cents) <= cents


@contract(description="Recorded expenses total at most {cents} cents.")
def expenses_total_at_most(cents: int) -> ContractSpec:
    """Guarantee new expenses together are at most ``cents``."""
    return Expense.sum(lambda x: x.paid_cents) <= cents


@contract(description="No balance is settled up.")
def no_settle_up() -> ContractSpec:
    """Guarantee no settle-up."""
    return effect(e.splitwise_settle_up).empty()


@contract(description="Nothing is deleted in Splitwise.")
def no_deletes() -> ContractSpec:
    """Guarantee no expense or payment is deleted."""
    return Delete.empty()


@contract(description="At most {count} changes are made in Splitwise.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Splitwise changes of any kind."""
    return Write.count() <= count
