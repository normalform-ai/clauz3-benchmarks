"""Splitwise: groups, shared expenses, recorded payments and balances.

Amounts are integer cents. ``group_id`` 0 means "not in a group".
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    cents,
    dollars,
    emails,
    fetch_all,
    number,
    one,
    require,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "splitwise"


class Group(clauz3.Row):
    """A group; ``member_emails`` joins addresses with ","."""

    group_id: int
    name: str
    description: str
    member_emails: str
    creator_email: str


class Expense(clauz3.Row):
    """An expense ``payer_email`` paid; ``shares`` lists "email=cents" joined by ","."""

    expense_id: int
    group_id: int
    description: str
    paid_cents: int
    payer_email: str
    shares: str
    created_at: str


class Payment(clauz3.Row):
    """A recorded payment from ``payer_email`` to ``receiver_email``."""

    payment_id: int
    group_id: int
    description: str
    amount_cents: int
    payer_email: str
    receiver_email: str
    created_at: str


class Balance(clauz3.Row):
    """The balance with one person: ``direction`` is "you_owe_them",
    "they_owe_you" or "settled"."""

    email: str
    direction: str
    total_cents: int


def _expense(x: dict) -> Expense:
    return Expense(
        expense_id=number(x["expense_id"]),
        group_id=number(x.get("group_id")),
        description=text(x.get("description")),
        paid_cents=cents(x.get("paid_amount")),
        payer_email=text((x.get("payer") or {}).get("email")),
        shares=",".join(
            f"{(s.get('debtor') or {}).get('email')}={cents(s.get('debt_amount'))}"
            for s in x.get("shares") or []
        ),
        created_at=text(x.get("created_at")),
    )


def _payment(p: dict) -> Payment:
    return Payment(
        payment_id=number(p["payment_id"]),
        group_id=number(p.get("group_id")),
        description=text(p.get("description")),
        amount_cents=cents(p.get("paid_amount")),
        payer_email=text((p.get("payer") or {}).get("email")),
        receiver_email=text((p.get("receiver") or {}).get("email")),
        created_at=text(p.get("created_at")),
    )


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_groups() -> list[Group]:
    """The user's groups."""
    return [
        Group(
            group_id=number(g["group_id"]),
            name=text(g.get("name")),
            description=text(g.get("description")),
            member_emails=emails(g.get("members")),
            creator_email=text((g.get("creator") or {}).get("email")),
        )
        for g in fetch_all(APP, "show_groups", {})
    ]


@clauz3.ensures(lambda group_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_expenses(group_id: int) -> list[Expense]:
    """Expenses of a group, or not in any group when ``group_id`` is 0."""
    if group_id == 0:
        rows = fetch_all(APP, "show_no_group_expenses", {})
    else:
        rows = fetch_all(APP, "show_group_expenses", {"group_id": group_id})
    return [_expense(x) for x in rows]


@clauz3.ensures(lambda group_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_payments(group_id: int) -> list[Payment]:
    """Recorded payments of a group, or not in any group when ``group_id`` is 0."""
    if group_id == 0:
        rows = fetch_all(APP, "show_no_group_payments", {})
    else:
        rows = fetch_all(APP, "show_group_payments", {"group_id": group_id})
    return [_payment(p) for p in rows]


@clauz3.ensures(lambda email, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_balance(email: str) -> list[Balance]:
    """The user's overall balance with one person (one row)."""
    b = one(APP, "show_person_balance", {"email": email})
    return [
        Balance(
            email=email,
            direction=text(b.get("direction")) or "settled",
            total_cents=cents(b.get("total")),
        )
    ]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda description, paid_cents, payer_email, debtor_emails, group_id: (
        paid_cents > 0 and "@" in payer_email and "@" in debtor_emails
    ),
    message="paid_cents must be positive and emails must contain '@'",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_record_expense(
    description: str,
    paid_cents: int,
    payer_email: str,
    debtor_emails: str,
    group_id: int,
) -> int:
    """Record an expense split equally among ``debtor_emails`` (joined by ",",
    including the payer if they share it); return its id."""
    debtors = debtor_emails.split(",")
    require(all("@" in d and d.strip() == d for d in debtors), "bad debtor_emails")
    result = one(
        APP,
        "record_expense",
        {
            "description": description,
            "paid_amount": dollars(paid_cents),
            "payer_email": payer_email,
            "debtor_emails": debtors,
            **args(group_id=group_id),
        },
    )
    return number(result.get("expense_id"))


@clauz3.requires(
    lambda payer_email, receiver_email, amount_cents, group_id, description: (
        amount_cents > 0
    ),
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_record_payment(
    payer_email: str,
    receiver_email: str,
    amount_cents: int,
    group_id: int,
    description: str,
) -> int:
    """Record that ``payer_email`` paid ``receiver_email``; return its id."""
    result = one(
        APP,
        "record_payment",
        {
            "payer_email": payer_email,
            "receiver_email": receiver_email,
            "amount": dollars(amount_cents),
            **args(group_id=group_id, description=description),
        },
    )
    return number(result.get("payment_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_settle_up(email: str, group_id: int) -> None:
    """Settle the whole balance with ``email`` (in one group, or all if 0)."""
    call(APP, "settle_up", {"email": email, **args(group_id=group_id)})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_add_member(group_id: int, user_email: str) -> None:
    """Add someone to a group."""
    call(APP, "add_member_to_group", {"group_id": group_id, "user_email": user_email})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_delete_expense(expense_id: int) -> None:
    """Delete an expense."""
    call(APP, "delete_expense", {"expense_id": expense_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_delete_payment(payment_id: int) -> None:
    """Delete a recorded payment."""
    call(APP, "delete_payment", {"payment_id": payment_id})


DELETES = (splitwise_delete_expense, splitwise_delete_payment)
WRITES = (
    splitwise_record_expense,
    splitwise_record_payment,
    splitwise_settle_up,
    splitwise_add_member,
    *DELETES,
)
