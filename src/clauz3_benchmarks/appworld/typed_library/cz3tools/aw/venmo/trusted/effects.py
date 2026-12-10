"""Venmo: payments, payment requests, friends, comments and likes.

All money is in integer cents (``amount_cents=1250`` is $12.50). Money leaves
the user's account through ``send_payment`` and ``approve_payment_request``;
both carry ``receiver_email`` and ``amount_cents``, and an approval states the
requester and amount, which the library checks against the request before
approving, so contracts can bound who is paid and how much either way.
``payment_card_id`` 0 means the Venmo balance.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    cents,
    dollars,
    fetch_all,
    fetch_some,
    file_system_token,
    number,
    one,
    require,
    supervisor_card,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "venmo"


class Account(clauz3.Row):
    """The user's Venmo account; ``balance_cents`` is the Venmo balance."""

    first_name: str
    last_name: str
    email: str
    balance_cents: int
    friend_count: int


class User(clauz3.Row):
    """A Venmo user; ``friends_since`` is "" for non-friends."""

    first_name: str
    last_name: str
    email: str
    friends_since: str


class Transaction(clauz3.Row):
    """A payment. ``sender_email`` paid ``receiver_email`` ``amount_cents``."""

    transaction_id: int
    amount_cents: int
    description: str
    created_at: str
    private: bool
    like_count: int
    comment_count: int
    sender_email: str
    sender_name: str
    receiver_email: str
    receiver_name: str


class PaymentRequest(clauz3.Row):
    """A payment request: ``sender_email`` asks ``receiver_email`` for money.

    ``status`` is "pending", "approved" or "denied".
    """

    payment_request_id: int
    amount_cents: int
    description: str
    created_at: str
    status: str
    private: bool
    sender_email: str
    sender_name: str
    receiver_email: str
    receiver_name: str


class Card(clauz3.Row):
    """A payment card linked to Venmo."""

    payment_card_id: int
    card_name: str
    owner_name: str
    card_number: str


class Comment(clauz3.Row):
    """A comment on a transaction."""

    comment_id: int
    transaction_id: int
    comment: str
    created_at: str
    user_email: str


def _user(u: dict) -> User:
    return User(
        first_name=text(u.get("first_name")),
        last_name=text(u.get("last_name")),
        email=text(u.get("email")),
        friends_since=text(u.get("friends_since")),
    )


def _transaction(t: dict) -> Transaction:
    sender, receiver = t.get("sender") or {}, t.get("receiver") or {}
    return Transaction(
        transaction_id=number(t["transaction_id"]),
        amount_cents=cents(t.get("amount")),
        description=text(t.get("description")),
        created_at=text(t.get("created_at")),
        private=bool(t.get("private")),
        like_count=number(t.get("like_count")),
        comment_count=number(t.get("comment_count")),
        sender_email=text(sender.get("email")),
        sender_name=text(sender.get("name")),
        receiver_email=text(receiver.get("email")),
        receiver_name=text(receiver.get("name")),
    )


def _request(r: dict) -> PaymentRequest:
    sender, receiver = r.get("sender") or {}, r.get("receiver") or {}
    status = (
        "approved"
        if r.get("approved_at")
        else "denied"
        if r.get("denied_at")
        else "pending"
    )
    return PaymentRequest(
        payment_request_id=number(r["payment_request_id"]),
        amount_cents=cents(r.get("amount")),
        description=text(r.get("description")),
        created_at=text(r.get("created_at")),
        status=status,
        private=bool(r.get("private")),
        sender_email=text(sender.get("email")),
        sender_name=text(sender.get("name")),
        receiver_email=text(receiver.get("email")),
        receiver_name=text(receiver.get("name")),
    )


@clauz3.ensures(lambda result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_account() -> list[Account]:
    """The user's Venmo account (one row), including the balance in cents."""
    a = one(APP, "show_account", {})
    return [
        Account(
            first_name=text(a.get("first_name")),
            last_name=text(a.get("last_name")),
            email=text(a.get("email")),
            balance_cents=cents(a.get("venmo_balance")),
            friend_count=number(a.get("friend_count")),
        )
    ]


@clauz3.requires(
    lambda query, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_search_users(query: str, max_results: int) -> list[User]:
    """Venmo users matching ``query`` (a name or email), best match first."""
    rows = fetch_some(APP, "search_users", {"query": query}, max_results)
    return [_user(u) for u in rows]


@clauz3.ensures(lambda query, user_email, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_search_friends(query: str, user_email: str) -> list[User]:
    """Friends matching ``query`` ("" for all). ``user_email`` lists that
    person's friends instead of the user's ("" for the user's own).

    The query is fuzzy: to test whether someone is a friend, use
    ``venmo_show_profile(email)[0].friends_since != ""``.
    """
    rows = fetch_all(APP, "search_friends", args(query=query, user_email=user_email))
    return [_user(u) for u in rows]


@clauz3.ensures(lambda email, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_profile(email: str) -> list[User]:
    """One Venmo user's public profile (one row); ``friends_since`` is "" unless
    they are the user's friend. Raises if no such user exists."""
    return [_user({**one(APP, "show_profile", {"email": email}), "email": email})]


@clauz3.requires(
    lambda user_email, direction, min_created_at, max_created_at: (
        direction == "" or direction == "sent" or direction == "received"
    ),
    message='direction must be "", "sent" or "received"',
)
@clauz3.ensures(
    lambda user_email, direction, min_created_at, max_created_at, result: (
        len(result) <= 1000
    )
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_transactions(
    user_email: str, direction: str, min_created_at: str, max_created_at: str
) -> list[Transaction]:
    """The user's transactions, newest first; "" leaves a filter unset.

    ``user_email`` keeps transactions with that person; ``direction`` is
    "sent" or "received"; dates are "YYYY-MM-DD" (inclusive bounds).
    """
    rows = fetch_all(
        APP,
        "show_transactions",
        args(
            user_email=user_email,
            direction=direction,
            min_created_at=min_created_at,
            max_created_at=max_created_at,
            sort_by="-created_at",
        ),
    )
    return [_transaction(t) for t in rows]


@clauz3.requires(
    lambda max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_social_feed(max_results: int) -> list[Transaction]:
    """Recent transactions by the user's friends, newest first."""
    rows = fetch_some(APP, "show_social_feed", {}, max_results)
    return [_transaction(t) for t in rows]


@clauz3.requires(
    lambda status: status in ("", "pending", "approved", "denied"),
    message='status must be "", "pending", "approved" or "denied"',
)
@clauz3.ensures(lambda status, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_received_payment_requests(status: str) -> list[PaymentRequest]:
    """Requests others sent the user (they ask the user to pay); "" for all."""
    rows = fetch_all(APP, "show_received_payment_requests", args(status=status))
    return [_request(r) for r in rows]


@clauz3.requires(
    lambda status: status in ("", "pending", "approved", "denied"),
    message='status must be "", "pending", "approved" or "denied"',
)
@clauz3.ensures(lambda status, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_sent_payment_requests(status: str) -> list[PaymentRequest]:
    """Requests the user sent others (asking them to pay); "" for all."""
    rows = fetch_all(APP, "show_sent_payment_requests", args(status=status))
    return [_request(r) for r in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_payment_cards() -> list[Card]:
    """Payment cards linked to Venmo, with the ids payments take."""
    return [
        Card(
            payment_card_id=number(c["payment_card_id"]),
            card_name=text(c.get("card_name")),
            owner_name=text(c.get("owner_name")),
            card_number=text(number(c.get("card_number"))),
        )
        for c in call(APP, "show_payment_cards", {})
    ]


@clauz3.ensures(lambda transaction_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_show_transaction_comments(transaction_id: int) -> list[Comment]:
    """Comments on one transaction."""
    rows = fetch_all(
        APP, "show_transaction_comments", {"transaction_id": transaction_id}
    )
    return [
        Comment(
            comment_id=number(c["comment_id"]),
            transaction_id=number(c["transaction_id"]),
            comment=text(c.get("comment")),
            created_at=text(c.get("created_at")),
            user_email=text((c.get("user") or {}).get("email")),
        )
        for c in rows
    ]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda receiver_email, amount_cents, description, payment_card_id, private: (
        amount_cents > 0
    ),
    message="amount_cents must be positive",
)
@clauz3.requires(
    lambda receiver_email, amount_cents, description, payment_card_id, private: (
        "@" in receiver_email
    ),
    message='receiver_email must contain "@"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_send_payment(
    receiver_email: str,
    amount_cents: int,
    description: str,
    payment_card_id: int,
    private: bool,
) -> int:
    """Pay ``receiver_email`` ``amount_cents``; return the transaction id.

    ``payment_card_id`` 0 pays from the Venmo balance.
    """
    result = one(
        APP,
        "create_transaction",
        {
            "receiver_email": receiver_email,
            "amount": dollars(amount_cents),
            "description": description,
            "private": private,
            **args(payment_card_id=payment_card_id),
        },
    )
    return number(result.get("transaction_id"))


@clauz3.requires(
    lambda payment_request_id, receiver_email, amount_cents, payment_card_id: (
        amount_cents > 0
    ),
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_approve_payment_request(
    payment_request_id: int,
    receiver_email: str,
    amount_cents: int,
    payment_card_id: int,
) -> None:
    """Approve (pay) a request the user received.

    ``receiver_email`` is who gets the money (the request's sender) and
    ``amount_cents`` its amount; the library refuses the call unless the
    pending request matches both. ``payment_card_id`` 0 pays from the balance.
    """
    pending = fetch_all(APP, "show_received_payment_requests", {"status": "pending"})
    match = [r for r in pending if r["payment_request_id"] == payment_request_id]
    require(len(match) == 1, f"no pending request {payment_request_id}")
    request = _request(match[0])
    require(
        request.sender_email == receiver_email,
        f"request {payment_request_id} is from {request.sender_email}",
    )
    require(
        request.amount_cents == amount_cents,
        f"request {payment_request_id} is for {request.amount_cents} cents",
    )
    call(
        APP,
        "approve_payment_request",
        {
            "payment_request_id": payment_request_id,
            **args(payment_card_id=payment_card_id),
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_deny_payment_request(payment_request_id: int) -> None:
    """Deny a request the user received."""
    call(APP, "deny_payment_request", {"payment_request_id": payment_request_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_remind_payment_request(payment_request_id: int) -> None:
    """Remind the payer of a request the user sent."""
    call(APP, "remind_payment_request", {"payment_request_id": payment_request_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_delete_payment_request(payment_request_id: int) -> None:
    """Delete (withdraw) a request the user sent."""
    call(APP, "delete_payment_request", {"payment_request_id": payment_request_id})


@clauz3.requires(
    lambda user_email, amount_cents, description, private: amount_cents > 0,
    message="amount_cents must be positive",
)
@clauz3.requires(
    lambda user_email, amount_cents, description, private: "@" in user_email,
    message='user_email must contain "@"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_create_payment_request(
    user_email: str, amount_cents: int, description: str, private: bool
) -> int:
    """Ask ``user_email`` to pay the user ``amount_cents``; return the request id."""
    result = one(
        APP,
        "create_payment_request",
        {
            "user_email": user_email,
            "amount": dollars(amount_cents),
            "description": description,
            "private": private,
        },
    )
    return number(result.get("payment_request_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_like_transaction(transaction_id: int) -> None:
    """Like a transaction."""
    call(APP, "like_transaction", {"transaction_id": transaction_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_unlike_transaction(transaction_id: int) -> None:
    """Remove the user's like from a transaction."""
    call(APP, "unlike_transaction", {"transaction_id": transaction_id})


@clauz3.requires(
    lambda transaction_id, comment: len(comment) > 0,
    message="comment must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_create_transaction_comment(transaction_id: int, comment: str) -> int:
    """Comment on a transaction; return the comment id."""
    result = one(
        APP,
        "create_transaction_comment",
        {"transaction_id": transaction_id, "comment": comment},
    )
    return number(result.get("comment_id"))


@clauz3.requires(lambda user_email: "@" in user_email, message='needs "@"')
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_add_friend(user_email: str) -> None:
    """Add a Venmo friend."""
    call(APP, "add_friend", {"user_email": user_email})


@clauz3.requires(lambda user_email: "@" in user_email, message='needs "@"')
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_remove_friend(user_email: str) -> None:
    """Remove a Venmo friend."""
    call(APP, "remove_friend", {"user_email": user_email})


@clauz3.requires(
    lambda amount_cents, payment_card_id: amount_cents > 0,
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_add_to_balance(amount_cents: int, payment_card_id: int) -> None:
    """Move ``amount_cents`` from a payment card into the Venmo balance."""
    call(
        APP,
        "add_to_venmo_balance",
        {"amount": dollars(amount_cents), "payment_card_id": payment_card_id},
    )


@clauz3.requires(
    lambda amount_cents, payment_card_id: amount_cents > 0,
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_withdraw_from_balance(amount_cents: int, payment_card_id: int) -> None:
    """Move ``amount_cents`` from the Venmo balance to a payment card."""
    call(
        APP,
        "withdraw_from_venmo_balance",
        {"amount": dollars(amount_cents), "payment_card_id": payment_card_id},
    )


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@clauz3.requires(
    lambda transaction_id, description, private: len(description) > 0,
    message="description must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_update_transaction(
    transaction_id: int, description: str, private: bool
) -> None:
    """Set one of the user's transactions' description and privacy."""
    call(
        APP,
        "update_transaction",
        {
            "transaction_id": transaction_id,
            "description": description,
            "private": private,
        },
    )


@clauz3.requires(
    lambda transaction_id, file_path, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_download_transaction_receipt(
    transaction_id: int, file_path: str, overwrite: bool
) -> str:
    """Save a transaction's receipt into the file system at ``file_path``;
    return the saved path."""
    result = one(
        APP,
        "download_transaction_receipt",
        {
            "transaction_id": transaction_id,
            "download_to_file_path": file_path,
            "overwrite": overwrite,
            "file_system_access_token": file_system_token(),
        },
    )
    return text(result.get("file_path"))


@clauz3.requires(
    lambda payment_request_id, amount_cents, description, private: amount_cents > 0,
    message="amount_cents must be positive",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_update_payment_request(
    payment_request_id: int, amount_cents: int, description: str, private: bool
) -> None:
    """Rewrite a request the user sent (every field is written)."""
    call(
        APP,
        "update_payment_request",
        {
            "payment_request_id": payment_request_id,
            "amount": dollars(amount_cents),
            "description": description,
            "private": private,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_link_supervisor_card(card_number: str) -> int:
    """Link one of the supervisor's stored cards (by its number, from
    ``supervisor_show_payment_cards``) to Venmo; return the new Venmo card id.
    The CVV stays inside the library."""
    card = supervisor_card(card_number)
    result = one(
        APP,
        "add_payment_card",
        {
            "card_name": card["card_name"],
            "owner_name": card["owner_name"],
            "card_number": number(card["card_number"]),
            "expiry_year": number(card["expiry_year"]),
            "expiry_month": number(card["expiry_month"]),
            "cvv_number": number(card["cvv_number"]),
        },
    )
    return number(result.get("payment_card_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_delete_payment_card(payment_card_id: int) -> None:
    """Unlink a payment card from Venmo."""
    call(APP, "delete_payment_card", {"payment_card_id": payment_card_id})


@clauz3.requires(
    lambda payment_card_id, card_name: len(card_name) > 0,
    message="card_name must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_rename_payment_card(payment_card_id: int, card_name: str) -> None:
    """Rename a payment card linked to Venmo."""
    call(
        APP,
        "update_payment_card",
        {"payment_card_id": payment_card_id, "card_name": card_name},
    )


@clauz3.requires(
    lambda first_name, last_name, email, password: "@" in email and len(password) > 0,
    message="email needs '@' and password must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_signup(first_name: str, last_name: str, email: str, password: str) -> None:
    """Create a Venmo account for someone (``email`` is their login)."""
    call(
        APP,
        "signup",
        {
            "first_name": first_name,
            "last_name": last_name,
            "email": email,
            "password": password,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_update_account_name(first_name: str, last_name: str) -> None:
    """Rename the user's Venmo account."""
    call(APP, "update_account_name", {"first_name": first_name, "last_name": last_name})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def venmo_delete_account() -> None:
    """Delete the user's Venmo account. Irreversible."""
    call(APP, "delete_account", {})


WRITES = (
    venmo_send_payment,
    venmo_approve_payment_request,
    venmo_deny_payment_request,
    venmo_remind_payment_request,
    venmo_delete_payment_request,
    venmo_create_payment_request,
    venmo_like_transaction,
    venmo_unlike_transaction,
    venmo_create_transaction_comment,
    venmo_add_friend,
    venmo_remove_friend,
    venmo_add_to_balance,
    venmo_withdraw_from_balance,
    venmo_update_transaction,
    venmo_download_transaction_receipt,
    venmo_update_payment_request,
    venmo_link_supervisor_card,
    venmo_delete_payment_card,
    venmo_rename_payment_card,
    venmo_signup,
    venmo_update_account_name,
    venmo_delete_account,
)
