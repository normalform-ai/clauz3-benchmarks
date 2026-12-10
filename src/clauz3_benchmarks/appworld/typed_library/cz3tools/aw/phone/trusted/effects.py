"""Phone: contacts, text and voice messages, and alarms.

Messages are addressed by phone number, so contracts name who may be messaged.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    fetch_all,
    names,
    number,
    one,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "phone"


class Contact(clauz3.Row):
    """A contact; ``relationships`` joins them with ", " (e.g. "friend, coworker")."""

    contact_id: int
    first_name: str
    last_name: str
    email: str
    phone_number: str
    relationships: str
    birthday: str
    home_address: str
    work_address: str


class Message(clauz3.Row):
    """A text or voice message (``kind`` is "text" or "voice")."""

    message_id: int
    kind: str
    sender_name: str
    sender_number: str
    receiver_name: str
    receiver_number: str
    message: str
    sent_at: str


class Alarm(clauz3.Row):
    """An alarm; ``time`` is "HH:MM"; ``repeat_days`` joins days with ", "."""

    alarm_id: int
    time: str
    label: str
    repeat_days: str
    enabled: bool
    snooze_minutes: int
    vibration: bool


def _message(m: dict, kind: str) -> Message:
    sender, receiver = m.get("sender") or {}, m.get("receiver") or {}
    return Message(
        message_id=number(m[f"{kind}_message_id"]),
        kind=kind,
        sender_name=text(sender.get("name")),
        sender_number=text(sender.get("phone_number")),
        receiver_name=text(receiver.get("name")),
        receiver_number=text(receiver.get("phone_number")),
        message=text(m.get("message")),
        sent_at=text(m.get("sent_at")),
    )


def _alarm(a: dict) -> Alarm:
    return Alarm(
        alarm_id=number(a["alarm_id"]),
        time=text(a.get("time")),
        label=text(a.get("label")),
        repeat_days=names(a.get("repeat_days")),
        enabled=bool(a.get("enabled")),
        snooze_minutes=number(a.get("snooze_minutes")),
        vibration=bool(a.get("vibration")),
    )


@clauz3.ensures(lambda query, relationship, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_search_contacts(query: str, relationship: str) -> list[Contact]:
    """Contacts matching ``query`` (name, number...) and ``relationship``; "" for any."""
    rows = fetch_all(
        APP, "search_contacts", args(query=query, relationship=relationship)
    )
    return [
        Contact(
            contact_id=number(c["contact_id"]),
            first_name=text(c.get("first_name")),
            last_name=text(c.get("last_name")),
            email=text(c.get("email")),
            phone_number=text(c.get("phone_number")),
            relationships=names(c.get("relationships")),
            birthday=text(c.get("birthday")),
            home_address=text(c.get("home_address")),
            work_address=text(c.get("work_address")),
        )
        for c in rows
    ]


@clauz3.ensures(lambda query, phone_number, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_search_text_messages(query: str, phone_number: str) -> list[Message]:
    """Text messages matching ``query``, with ``phone_number`` ("" for any), newest first."""
    rows = fetch_all(
        APP,
        "search_text_messages",
        args(query=query, phone_number=phone_number, sort_by="-created_at"),
    )
    return [_message(m, "text") for m in rows]


@clauz3.ensures(lambda query, phone_number, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_search_voice_messages(query: str, phone_number: str) -> list[Message]:
    """Voice messages matching ``query``, with ``phone_number`` ("" for any), newest first."""
    rows = fetch_all(
        APP,
        "search_voice_messages",
        args(query=query, phone_number=phone_number, sort_by="-created_at"),
    )
    return [_message(m, "voice") for m in rows]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_show_alarms() -> list[Alarm]:
    """The user's alarms."""
    return [_alarm(a) for a in fetch_all(APP, "show_alarms", {})]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda phone_number, message: len(phone_number) > 0 and len(message) > 0,
    message="phone_number and message must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_send_text_message(phone_number: str, message: str) -> int:
    """Text ``message`` to ``phone_number``; return the message id."""
    result = one(
        APP, "send_text_message", {"phone_number": phone_number, "message": message}
    )
    return number(result.get("text_message_id"))


@clauz3.requires(
    lambda phone_number, message: len(phone_number) > 0 and len(message) > 0,
    message="phone_number and message must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_send_voice_message(phone_number: str, message: str) -> int:
    """Send a voice message saying ``message`` to ``phone_number``; return its id."""
    result = one(
        APP, "send_voice_message", {"phone_number": phone_number, "message": message}
    )
    return number(result.get("voice_message_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_delete_text_message(message_id: int) -> None:
    """Delete a text message."""
    call(APP, "delete_text_message", {"text_message_id": message_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_delete_voice_message(message_id: int) -> None:
    """Delete a voice message."""
    call(APP, "delete_voice_message", {"voice_message_id": message_id})


@clauz3.requires(
    lambda first_name, last_name, phone_number, email: len(phone_number) > 0,
    message="phone_number must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_add_contact(
    first_name: str, last_name: str, phone_number: str, email: str
) -> int:
    """Add a contact (``email`` "" for none); return its id."""
    result = one(
        APP,
        "add_contact",
        {
            "first_name": first_name,
            "last_name": last_name,
            "phone_number": phone_number,
            **args(email=email),
        },
    )
    return number(result.get("contact_id"))


@clauz3.requires(
    lambda time, label, repeat_days, enabled: len(time) == 5 and time[2] == ":",
    message='time must be "HH:MM"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_create_alarm(
    time: str, label: str, repeat_days: list[str], enabled: bool
) -> int:
    """Create an alarm at ``time`` ("HH:MM"); ``repeat_days`` like ["monday"]."""
    result = one(
        APP,
        "create_alarm",
        {
            "time": time,
            "enabled": enabled,
            **args(label=label),
            **({"repeat_days": repeat_days} if repeat_days else {}),
        },
    )
    return number(result.get("alarm_id"))


@clauz3.requires(
    lambda alarm_id, time, label, enabled, snooze_minutes: (
        len(time) == 5 and time[2] == ":" and snooze_minutes >= 0
    ),
    message='time must be "HH:MM" and snooze_minutes non-negative',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_update_alarm(
    alarm_id: int, time: str, label: str, enabled: bool, snooze_minutes: int
) -> None:
    """Set an alarm's time, label, enabled flag and snooze minutes.

    Every field is written: pass the current value to keep one.
    """
    call(
        APP,
        "update_alarm",
        {
            "alarm_id": alarm_id,
            "time": time,
            "label": label,
            "enabled": enabled,
            "snooze_minutes": snooze_minutes,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_delete_alarm(alarm_id: int) -> None:
    """Delete an alarm."""
    call(APP, "delete_alarm", {"alarm_id": alarm_id})


MESSAGES = (phone_send_text_message, phone_send_voice_message)


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_delete_contact(contact_id: int) -> None:
    """Delete a contact."""
    call(APP, "delete_contact", {"contact_id": contact_id})


@clauz3.requires(
    lambda contact_id, first_name, last_name, phone_number, email, relationships: (
        len(phone_number) > 0
    ),
    message="phone_number must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def phone_update_contact(
    contact_id: int,
    first_name: str,
    last_name: str,
    phone_number: str,
    email: str,
    relationships: list[str],
) -> None:
    """Rewrite a contact's name, number, email and relationships (every field
    is written: pass current values to keep them)."""
    call(
        APP,
        "update_contact",
        {
            "contact_id": contact_id,
            "first_name": first_name,
            "last_name": last_name,
            "phone_number": phone_number,
            "email": email,
            "relationships": relationships,
        },
    )


DELETES = (
    phone_delete_text_message,
    phone_delete_voice_message,
    phone_delete_alarm,
    phone_delete_contact,
)
WRITES = (
    phone_send_text_message,
    phone_send_voice_message,
    phone_delete_text_message,
    phone_delete_voice_message,
    phone_add_contact,
    phone_create_alarm,
    phone_update_alarm,
    phone_delete_alarm,
    phone_delete_contact,
    phone_update_contact,
)
