"""Gmail: read threads and emails; send, reply, forward and organise.

``recipients`` is one address or several joined by "," with no spaces, e.g.
``"ann@example.com,bob@example.com"``; the library splits on "," and refuses
anything else, so contracts over the exact text bound the actual recipients.
Replies and forwards name their recipients explicitly too.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    emails,
    fetch_some,
    names,
    number,
    one,
    require,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "gmail"
MARKS = {
    "read": "mark_thread_read",
    "unread": "mark_thread_unread",
    "archived": "mark_thread_archived",
    "unarchived": "mark_thread_unarchived",
    "starred": "mark_thread_starred",
    "unstarred": "mark_thread_unstarred",
    "spam": "mark_thread_spam",
    "not_spam": "mark_thread_not_spam",
}


class Thread(clauz3.Row):
    """An email thread; ``participants`` joins addresses with ","."""

    email_thread_id: int
    subject: str
    participants: str
    read: bool
    starred: bool
    archived: bool
    label: str
    email_count: int
    created_at: str
    updated_at: str


class Email(clauz3.Row):
    """One email; ``recipients`` joins addresses with ","; ``attachments`` joins
    file names with ", "."""

    email_id: int
    email_thread_id: int
    subject: str
    sender_email: str
    sender_name: str
    recipients: str
    body: str
    attachments: str
    created_at: str


class User(clauz3.Row):
    """A Gmail user."""

    first_name: str
    last_name: str
    email: str


def _addresses(recipients: str) -> list[str]:
    parts = recipients.split(",")
    require(
        all("@" in p and p.strip() == p and p for p in parts)
        and len(set(parts)) == len(parts),
        f"recipients must be distinct addresses joined by ',' without spaces: {recipients!r}",
    )
    return parts


def _email(m: dict, thread_id: int) -> Email:
    sender = m.get("sender") or {}
    return Email(
        email_id=number(m["email_id"]),
        email_thread_id=thread_id,
        subject=text(m.get("subject")),
        sender_email=text(sender.get("email")),
        sender_name=text(sender.get("name")),
        recipients=emails(m.get("recipients")),
        body=text(m.get("body")),
        attachments=names(m.get("attachments"), "file_name"),
        created_at=text(m.get("created_at")),
    )


@clauz3.requires(
    lambda box, query, from_email, to_email, max_results: (
        box in ("inbox", "outbox", "archived", "spam")
    ),
    message='box must be "inbox", "outbox", "archived" or "spam"',
)
@clauz3.requires(
    lambda box, query, from_email, to_email, max_results: (
        max_results >= 1 and max_results <= 100
    ),
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(
    lambda box, query, from_email, to_email, max_results, result: (
        len(result) <= max_results
    )
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_show_threads(
    box: str, query: str, from_email: str, to_email: str, max_results: int
) -> list[Thread]:
    """Threads in a mailbox matching ``query``, newest first; ``from_email`` and
    ``to_email`` keep threads with mail from or to that exact address ("" for
    any)."""
    rows = fetch_some(
        APP,
        f"show_{box}_threads",
        args(
            query=query, from_email=from_email, to_email=to_email, sort_by="-updated_at"
        ),
        max_results,
    )
    return [
        Thread(
            email_thread_id=number(t["email_thread_id"]),
            subject=text(t.get("subject")),
            participants=emails(t.get("participants")),
            read=bool(t.get("read")),
            starred=bool(t.get("starred")),
            archived=bool(t.get("archived")),
            label=text(t.get("label")),
            email_count=len(t.get("email_ids") or []),
            created_at=text(t.get("created_at")),
            updated_at=text(t.get("updated_at")),
        )
        for t in rows
    ]


@clauz3.ensures(lambda email_thread_id, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_show_thread_emails(email_thread_id: int) -> list[Email]:
    """The emails of a thread, oldest first, with bodies."""
    thread = one(APP, "show_thread", {"email_thread_id": email_thread_id})
    return [_email(m, email_thread_id) for m in thread.get("emails") or []]


@clauz3.requires(
    lambda query, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_search_users(query: str, max_results: int) -> list[User]:
    """Gmail users matching ``query`` (name or address)."""
    rows = fetch_some(APP, "search_users", args(query=query), max_results)
    return [
        User(
            first_name=text(u.get("first_name")),
            last_name=text(u.get("last_name")),
            email=text(u.get("email")),
        )
        for u in rows
    ]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda recipients, subject, body: "@" in recipients and " " not in recipients,
    message="recipients must be addresses joined by ',' without spaces",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_send_email(recipients: str, subject: str, body: str) -> int:
    """Send a new email; return its thread id."""
    result = one(
        APP,
        "send_email",
        {"email_addresses": _addresses(recipients), "subject": subject, "body": body},
    )
    return number(result.get("sent_email_thread_id"))


@clauz3.requires(
    lambda email_thread_id, email_id, recipients, body: (
        "@" in recipients and " " not in recipients
    ),
    message="recipients must be addresses joined by ',' without spaces",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_reply_to_email(
    email_thread_id: int, email_id: int, recipients: str, body: str
) -> None:
    """Reply to an email in a thread, addressed to ``recipients``."""
    call(
        APP,
        "reply_to_email",
        {
            "email_thread_id": email_thread_id,
            "email_id": email_id,
            "body": body,
            "email_addresses": _addresses(recipients),
        },
    )


@clauz3.requires(
    lambda email_thread_id, email_id, recipients: (
        "@" in recipients and " " not in recipients
    ),
    message="recipients must be addresses joined by ',' without spaces",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_forward_email(email_thread_id: int, email_id: int, recipients: str) -> None:
    """Forward one email of a thread to ``recipients``."""
    call(
        APP,
        "forward_email_from_thread",
        {
            "email_thread_id": email_thread_id,
            "email_id": email_id,
            "email_addresses": _addresses(recipients),
        },
    )


@clauz3.requires(
    lambda email_thread_id, mark: (
        mark
        in (
            "read",
            "unread",
            "archived",
            "unarchived",
            "starred",
            "unstarred",
            "spam",
            "not_spam",
        )
    ),
    message="mark must be read, unread, archived, unarchived, starred, unstarred, spam or not_spam",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_mark_thread(email_thread_id: int, mark: str) -> None:
    """Mark a thread read, unread, archived, unarchived, starred, unstarred,
    spam or not_spam."""
    call(APP, MARKS[mark], {"email_thread_id": email_thread_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_label_thread(email_thread_id: int, label: str) -> None:
    """Set a thread's label ("" removes it)."""
    if label == "":
        call(APP, "unlabel_thread", {"email_thread_id": email_thread_id})
    else:
        call(APP, "label_thread", {"email_thread_id": email_thread_id, "label": label})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_delete_thread(email_thread_id: int) -> None:
    """Delete a thread."""
    call(APP, "delete_thread", {"email_thread_id": email_thread_id})


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@clauz3.requires(
    lambda email_thread_id, recipients: "@" in recipients and " " not in recipients,
    message="recipients must be addresses joined by ',' without spaces",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_forward_thread(email_thread_id: int, recipients: str) -> None:
    """Forward a whole thread to ``recipients``."""
    call(
        APP,
        "forward_email_thread",
        {"email_thread_id": email_thread_id, "email_addresses": _addresses(recipients)},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def gmail_delete_email(email_thread_id: int, email_id: int) -> None:
    """Delete one email from a thread."""
    call(
        APP,
        "delete_email_in_thread",
        {"email_thread_id": email_thread_id, "email_id": email_id},
    )


OUTGOING = (
    gmail_send_email,
    gmail_reply_to_email,
    gmail_forward_email,
    gmail_forward_thread,
)
FORWARDS = (gmail_forward_email, gmail_forward_thread)
DELETES = (gmail_delete_thread, gmail_delete_email)
WRITES = (*OUTGOING, gmail_mark_thread, gmail_label_thread, *DELETES)
