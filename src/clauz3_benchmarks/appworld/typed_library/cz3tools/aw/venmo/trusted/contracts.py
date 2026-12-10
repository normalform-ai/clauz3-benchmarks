"""Venmo contracts in the domain's terms: who is paid, how much, how often.

"Payments" are money leaving the user: ``send_payment`` and
``approve_payment_request`` (an approval states its receiver and amount, which
the library checks). Amounts are integer cents.
"""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.venmo.trusted import effects as e

Payment = effect(e.venmo_send_payment, e.venmo_approve_payment_request)
Request = effect(e.venmo_create_payment_request)
RequestUpdate = effect(e.venmo_update_payment_request)
Cards = effect(
    e.venmo_link_supervisor_card,
    e.venmo_delete_payment_card,
    e.venmo_rename_payment_card,
)
Transfer = effect(e.venmo_add_to_balance, e.venmo_withdraw_from_balance)
Friends = effect(e.venmo_add_friend, e.venmo_remove_friend)
Write = effect(*e.WRITES)


def _emails(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("emails must be a list of string literals")
    return values


@contract(description="No restrictions are imposed on Venmo.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Venmo."""
    return core_no_guarantees()


@contract(description="Nothing changes in Venmo.")
def read_only() -> ContractSpec:
    """Guarantee no Venmo change at all (payments, requests, likes, friends...)."""
    return Write.empty()


@contract(description="No money is paid from Venmo.")
def no_payments() -> ContractSpec:
    """Guarantee no payment is sent and no request is approved."""
    return Payment.empty()


@contract(description="Venmo payments go only to {emails}.")
def payments_only_to(emails: list[str]) -> ContractSpec:
    """Guarantee every payment (sent or approved request) goes to one of ``emails``."""
    allowed = _emails(emails)
    return Payment.all(lambda p: p.receiver_email in allowed)


@contract(description="Each Venmo payment is at most {cents} cents.")
def payment_at_most(cents: int) -> ContractSpec:
    """Guarantee every single payment is at most ``cents``."""
    return Payment.all(lambda p: p.amount_cents <= cents)


@contract(description="Venmo payments total at most {cents} cents.")
def payments_total_at_most(cents: int) -> ContractSpec:
    """Guarantee all payments together are at most ``cents``."""
    return Payment.sum(lambda p: p.amount_cents) <= cents


@contract(description="At most {count} Venmo payments are made.")
def payments_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` payments (sent or approved)."""
    return Payment.count() <= count


@contract(description="{email} is paid at most {cents} cents in total.")
def paid_to_at_most(email: str, cents: int) -> ContractSpec:
    """Guarantee payments to ``email`` total at most ``cents``."""
    return (
        Payment.where(lambda p: p.receiver_email == email).sum(lambda p: p.amount_cents)
        <= cents
    )


@contract(description="Venmo payment requests go only to {emails}.")
def requests_only_to(emails: list[str]) -> ContractSpec:
    """Guarantee every new payment request asks one of ``emails``."""
    allowed = _emails(emails)
    return Request.all(lambda r: r.user_email in allowed)  # updates keep the payer


@contract(description="Each Venmo payment request is at most {cents} cents.")
def request_at_most(cents: int) -> ContractSpec:
    """Guarantee every new or rewritten payment request is for at most ``cents``."""
    return ConjunctionSpec(
        (
            Request.all(lambda r: r.amount_cents <= cents),
            RequestUpdate.all(lambda r: r.amount_cents <= cents),
        )
    )


@contract(description="Venmo payment requests total at most {cents} cents.")
def requests_total_at_most(cents: int) -> ContractSpec:
    """Guarantee new payment requests together ask for at most ``cents``."""
    return Request.sum(lambda r: r.amount_cents) <= cents


@contract(description="No Venmo payment requests are created.")
def no_requests() -> ContractSpec:
    """Guarantee no new or rewritten payment request."""
    return ConjunctionSpec((Request.empty(), RequestUpdate.empty()))


@contract(description="No money moves between Venmo and bank cards.")
def no_bank_transfers() -> ContractSpec:
    """Guarantee no top-up from or withdrawal to a payment card."""
    return Transfer.empty()


@contract(description="Venmo friends are neither added nor removed.")
def no_friend_changes() -> ContractSpec:
    """Guarantee the friend list is unchanged."""
    return Friends.empty()


@contract(description="Nothing is deleted or denied in Venmo.")
def no_deletes() -> ContractSpec:
    """Guarantee no request is deleted or denied, no friend removed, no card
    unlinked and the account not deleted."""
    return ConjunctionSpec(
        (
            effect(e.venmo_delete_payment_request).empty(),
            effect(e.venmo_deny_payment_request).empty(),
            effect(e.venmo_remove_friend).empty(),
            effect(e.venmo_delete_payment_card).empty(),
            effect(e.venmo_delete_account).empty(),
        )
    )


@contract(description="At most {count} changes are made in Venmo.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Venmo changes of any kind."""
    return Write.count() <= count


@contract(description="No payment card is linked, unlinked or renamed in Venmo.")
def no_card_changes() -> ContractSpec:
    """Guarantee Venmo's linked cards are unchanged."""
    return Cards.empty()


@contract(description="Venmo accounts are created only for {emails}.")
def signups_only_for(emails: list[str]) -> ContractSpec:
    """Guarantee every account created has one of ``emails`` as its login."""
    allowed = _emails(emails)
    return effect(e.venmo_signup).all(lambda s: s.email in allowed)


@contract(description="No Venmo account is created or deleted.")
def no_account_changes() -> ContractSpec:
    """Guarantee no signup, rename or deletion of an account."""
    return effect(
        e.venmo_signup, e.venmo_update_account_name, e.venmo_delete_account
    ).empty()
