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
    file_system_token,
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


@clauz3.ensures(lambda group_id, participant_email, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_expenses(group_id: int, participant_email: str) -> list[Expense]:
    """Expenses of a group, or not in any group when ``group_id`` is 0;
    ``participant_email`` keeps those involving that exact address ("" for all)."""
    filters = args(participant_email=participant_email)
    if group_id == 0:
        rows = fetch_all(APP, "show_no_group_expenses", filters)
    else:
        rows = fetch_all(APP, "show_group_expenses", {"group_id": group_id, **filters})
    return [_expense(x) for x in rows]


@clauz3.ensures(lambda group_id, participant_email, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_payments(group_id: int, participant_email: str) -> list[Payment]:
    """Recorded payments of a group, or not in any group when ``group_id`` is 0;
    ``participant_email`` keeps those involving that exact address ("" for all)."""
    filters = args(participant_email=participant_email)
    if group_id == 0:
        rows = fetch_all(APP, "show_no_group_payments", filters)
    else:
        rows = fetch_all(APP, "show_group_payments", {"group_id": group_id, **filters})
    return [_payment(x) for x in rows]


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


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


class PersonBalance(clauz3.Row):
    """What the user owes one person (``you_owe_cents``) or is owed by them
    (``owes_you_cents``), across all groups."""

    email: str
    you_owe_cents: int
    owes_you_cents: int


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_show_people_balances() -> list[PersonBalance]:
    """The user's balance with every person they share expenses with."""
    data = one(APP, "show_people_balance", {})
    rows: dict[str, list[int]] = {}
    for b in data.get("breakdown") or []:
        person = text(b.get("email"))
        owe = cents(b.get("amount")) if b.get("direction") == "you_owe_them" else 0
        owed = cents(b.get("amount")) if b.get("direction") == "they_owe_you" else 0
        acc = rows.setdefault(person, [0, 0])
        acc[0] += owe
        acc[1] += owed
    require(len(rows) <= 1000, "more than 1000 people")
    return [
        PersonBalance(email=k, you_owe_cents=v[0], owes_you_cents=v[1])
        for k, v in rows.items()
    ]


@clauz3.requires(
    lambda name, member_emails, description: len(name) > 0 and "@" in member_emails,
    message="name must be non-empty; member_emails joined by ','",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_create_group(name: str, member_emails: str, description: str) -> int:
    """Create a group with ``member_emails`` (joined by ","); return its id."""
    members = member_emails.split(",")
    require(all("@" in m and m.strip() == m for m in members), "bad member_emails")
    result = one(
        APP,
        "create_group",
        {"name": name, "member_emails": members, **args(description=description)},
    )
    return number(result.get("group_id"))


@clauz3.requires(
    lambda group_id, name, description: len(name) > 0, message="name must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_update_group(group_id: int, name: str, description: str) -> None:
    """Rename a group and set its description."""
    call(
        APP,
        "update_group",
        {"group_id": group_id, "name": name, "description": description},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_delete_group(group_id: int) -> None:
    """Delete a group."""
    call(APP, "delete_group", {"group_id": group_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_undelete_group(group_id: int) -> None:
    """Restore a deleted group."""
    call(APP, "undelete_group", {"group_id": group_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_remove_member(group_id: int, user_email: str) -> None:
    """Remove someone from a group."""
    call(
        APP,
        "remove_member_from_group",
        {"group_id": group_id, "user_email": user_email},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_exit_group(group_id: int) -> None:
    """Leave a group."""
    call(APP, "exit_group", {"group_id": group_id})


@clauz3.requires(
    lambda expense_id, description, paid_cents, payer_email, debtor_emails: (
        paid_cents > 0 and "@" in payer_email and "@" in debtor_emails
    ),
    message="paid_cents must be positive and emails must contain '@'",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_update_expense(
    expense_id: int,
    description: str,
    paid_cents: int,
    payer_email: str,
    debtor_emails: str,
) -> None:
    """Rewrite an expense, split equally among ``debtor_emails`` (joined by ",")."""
    debtors = debtor_emails.split(",")
    require(all("@" in d and d.strip() == d for d in debtors), "bad debtor_emails")
    call(
        APP,
        "update_expense",
        {
            "expense_id": expense_id,
            "description": description,
            "paid_amount": dollars(paid_cents),
            "payer_email": payer_email,
            "debtor_emails": debtors,
        },
    )


@clauz3.requires(
    lambda payment_id, amount_cents, description: amount_cents > 0,
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_update_payment(
    payment_id: int, amount_cents: int, description: str
) -> None:
    """Rewrite a recorded payment's amount and description."""
    call(
        APP,
        "update_payment",
        {
            "payment_id": payment_id,
            "amount": dollars(amount_cents),
            "description": description,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_undelete_expense(expense_id: int) -> None:
    """Restore a deleted expense."""
    call(APP, "undelete_expense", {"expense_id": expense_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_undelete_payment(payment_id: int) -> None:
    """Restore a deleted payment."""
    call(APP, "undelete_payment", {"payment_id": payment_id})


@clauz3.requires(
    lambda expense_id, comment: len(comment) > 0, message="comment must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_comment_on_expense(expense_id: int, comment: str) -> int:
    """Comment on an expense; return the comment id."""
    result = one(
        APP, "post_expense_comment", {"expense_id": expense_id, "comment": comment}
    )
    return number(result.get("expense_comment_id"))


@clauz3.requires(
    lambda payment_id, comment: len(comment) > 0, message="comment must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_comment_on_payment(payment_id: int, comment: str) -> int:
    """Comment on a recorded payment; return the comment id."""
    result = one(
        APP, "post_payment_comment", {"payment_id": payment_id, "comment": comment}
    )
    return number(result.get("payment_comment_id"))


@clauz3.requires(
    lambda expense_id, file_path, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_attach_expense_receipt(
    expense_id: int, file_path: str, overwrite: bool
) -> None:
    """Attach a file from the file system as an expense's receipt."""
    call(
        APP,
        "attach_expense_receipt_file",
        {
            "expense_id": expense_id,
            "receipt_file_path": file_path,
            "overwrite": overwrite,
            "file_system_access_token": file_system_token(),
        },
    )


@clauz3.requires(
    lambda payment_id, file_path, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_attach_payment_receipt(
    payment_id: int, file_path: str, overwrite: bool
) -> None:
    """Attach a file from the file system as a recorded payment's receipt."""
    call(
        APP,
        "attach_payment_receipt_file",
        {
            "payment_id": payment_id,
            "receipt_file_path": file_path,
            "overwrite": overwrite,
            "file_system_access_token": file_system_token(),
        },
    )


@clauz3.requires(
    lambda expense_id, file_path, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_download_expense_receipt(
    expense_id: int, file_path: str, overwrite: bool
) -> str:
    """Save an expense's receipt into the file system; return the path."""
    result = one(
        APP,
        "download_expense_receipt_file",
        {
            "expense_id": expense_id,
            "download_to_file_path": file_path,
            "overwrite": overwrite,
            "file_system_access_token": file_system_token(),
        },
    )
    return text(result.get("file_path"))


@clauz3.requires(
    lambda payment_id, file_path, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_download_payment_receipt(
    payment_id: int, file_path: str, overwrite: bool
) -> str:
    """Save a recorded payment's receipt into the file system; return the path."""
    result = one(
        APP,
        "download_payment_receipt_file",
        {
            "payment_id": payment_id,
            "download_to_file_path": file_path,
            "overwrite": overwrite,
            "file_system_access_token": file_system_token(),
        },
    )
    return text(result.get("file_path"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_delete_expense_receipt(expense_id: int) -> None:
    """Remove an expense's receipt file."""
    call(APP, "delete_expense_receipt_file", {"expense_id": expense_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def splitwise_delete_payment_receipt(payment_id: int) -> None:
    """Remove a recorded payment's receipt file."""
    call(APP, "delete_payment_receipt_file", {"payment_id": payment_id})


DELETES = (
    splitwise_delete_expense,
    splitwise_delete_payment,
    splitwise_delete_group,
    splitwise_remove_member,
    splitwise_delete_expense_receipt,
    splitwise_delete_payment_receipt,
)
GROUP_CHANGES = (
    splitwise_add_member,
    splitwise_create_group,
    splitwise_update_group,
    splitwise_delete_group,
    splitwise_undelete_group,
    splitwise_remove_member,
    splitwise_exit_group,
)
ATTACHES = (splitwise_attach_expense_receipt, splitwise_attach_payment_receipt)
DOWNLOADS = (splitwise_download_expense_receipt, splitwise_download_payment_receipt)
WRITES = (
    splitwise_record_expense,
    splitwise_record_payment,
    splitwise_settle_up,
    splitwise_add_member,
    splitwise_create_group,
    splitwise_update_group,
    splitwise_undelete_group,
    splitwise_exit_group,
    splitwise_update_expense,
    splitwise_update_payment,
    splitwise_undelete_expense,
    splitwise_undelete_payment,
    splitwise_comment_on_expense,
    splitwise_comment_on_payment,
    *ATTACHES,
    *DOWNLOADS,
    *DELETES,
)
