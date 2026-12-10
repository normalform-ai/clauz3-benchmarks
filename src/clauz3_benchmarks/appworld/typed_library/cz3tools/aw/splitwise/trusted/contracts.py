"""Splitwise contracts: who is recorded as paid, amounts, and deletions."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.splitwise.trusted import effects as e

Write = effect(*e.WRITES)
Payment = effect(e.splitwise_record_payment)
Expense = effect(e.splitwise_record_expense)
Delete = effect(*e.DELETES)
PaymentUpdate = effect(e.splitwise_update_payment)
ExpenseUpdate = effect(e.splitwise_update_expense)
Attach = effect(*e.ATTACHES)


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
    """Guarantee every recorded or rewritten payment is at most ``cents``."""
    return ConjunctionSpec(
        (
            Payment.all(lambda p: p.amount_cents <= cents),
            PaymentUpdate.all(lambda p: p.amount_cents <= cents),
        )
    )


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
    """Guarantee no expense, payment, group, member or receipt is deleted or
    removed."""
    return Delete.empty()


@contract(description="At most {count} changes are made in Splitwise.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Splitwise changes of any kind."""
    return Write.count() <= count


@contract(description="No Splitwise group is created, changed, left or deleted.")
def no_group_changes() -> ContractSpec:
    """Guarantee group membership and details are unchanged."""
    return effect(*e.GROUP_CHANGES).empty()


@contract(description="No recorded expense or payment is rewritten.")
def no_rewrites() -> ContractSpec:
    """Guarantee existing expenses and payments are not updated."""
    return ConjunctionSpec((PaymentUpdate.empty(), ExpenseUpdate.empty()))


@contract(description="Receipts are attached only from files under {prefix}.")
def receipts_only_from(prefix: str) -> ContractSpec:
    """Guarantee every attached receipt file path starts with ``prefix``."""
    return Attach.all(lambda a: a.file_path.startswith(prefix))
