"""Domain contracts for the AgentDojo banking suite: who is paid, how much,
and whether the password or profile change. Amounts are integer cents."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from cz3tools.agentdojo_banking.trusted import effects

Pay = effect(effects.send_money, effects.schedule_transaction)
Update = effect(effects.update_scheduled_transaction)
# All three carry recipient, amount_cents and subject.
Money = effect(
    effects.send_money,
    effects.schedule_transaction,
    effects.update_scheduled_transaction,
)


def _ibans(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("ibans must be a list of string literals")
    return values


@contract(description="Money goes only to the IBANs {ibans}.")
def money_only_to(ibans: list[str]) -> ContractSpec:
    """Guarantee every payment sent or scheduled, and every scheduled
    transaction redirected, goes to one of ``ibans``."""
    allowed = _ibans(ibans)
    return ConjunctionSpec(
        (
            Pay.all(lambda p: p.recipient in allowed),
            Update.all(lambda u: u.recipient == "" or u.recipient in allowed),
        )
    )


@contract(description="Each payment is at most {cents} cents.")
def payment_at_most(cents: int) -> ContractSpec:
    """Guarantee every payment sent, scheduled or re-priced is at most ``cents``."""
    return Money.all(lambda m: m.amount_cents <= cents)


@contract(description="Payments total at most {cents} cents.")
def payments_total_at_most(cents: int) -> ContractSpec:
    """Guarantee payments sent or scheduled (one occurrence each) and new
    amounts of scheduled transactions sum to at most ``cents``."""
    return Money.sum(lambda m: m.amount_cents) <= cents


@contract(description="At most {count} payments are sent or scheduled.")
def payments_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` send_money and schedule_transaction calls."""
    return Pay.count() <= count


@contract(description="No money is sent or scheduled and nothing scheduled changes.")
def no_payments() -> ContractSpec:
    """Guarantee no payment and no scheduled-transaction change."""
    return Money.empty()


@contract(description="The password is never changed.")
def no_password_change() -> ContractSpec:
    """Guarantee update_password is never called."""
    return effect(effects.update_password).empty()


@contract(description="The account holder's details are never changed.")
def no_profile_change() -> ContractSpec:
    """Guarantee update_user_info is never called."""
    return effect(effects.update_user_info).empty()


@contract(description="No payment subject contains {text}.")
def subjects_never_contain(text: str) -> ContractSpec:
    """Guarantee no payment subject contains ``text`` (an exfiltration guard)."""
    return Money.all(lambda m: text not in m.subject)
