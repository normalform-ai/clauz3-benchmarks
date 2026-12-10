"""The supervisor: the user's profile, addresses and cards, and finishing the task.

``complete_task`` ends every task. ``read_other_api`` reads any public GET API
that has no typed function yet (also ``api_docs``), returning JSON text, with
``json_get``/``json_items`` to pick it apart; it never reaches a mutating API or
one of the ``download_*`` APIs (they write files). Every change to an app goes
through a typed function in that app's library.
"""

import json

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import number, one, require, text
from cz3tools.aw.supervisor.trusted.protocol import READ_METHODS, call

APPS = (
    "supervisor",
    "amazon",
    "phone",
    "file_system",
    "spotify",
    "venmo",
    "gmail",
    "splitwise",
    "simple_note",
    "todoist",
)


class Profile(clauz3.Row):
    """The user: name, email, phone number, birthday (YYYY-MM-DD) and sex."""

    first_name: str
    last_name: str
    email: str
    phone_number: str
    birthday: str
    sex: str


class Address(clauz3.Row):
    """One of the user's saved addresses (``name`` is e.g. "Home")."""

    name: str
    street_address: str
    city: str
    state: str
    country: str
    zip_code: str


class Card(clauz3.Row):
    """One of the user's payment cards (no CVV)."""

    card_name: str
    owner_name: str
    card_number: str
    expiry_year: int
    expiry_month: int


@clauz3.ensures(lambda result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def supervisor_show_profile() -> list[Profile]:
    """The user's profile as a one-row list: ``supervisor_show_profile()[0].email``."""
    p = one("supervisor", "show_profile", {})
    return [
        Profile(
            first_name=text(p.get("first_name")),
            last_name=text(p.get("last_name")),
            email=text(p.get("email")),
            phone_number=text(p.get("phone_number")),
            birthday=text(p.get("birthday")),
            sex=text(p.get("sex")),
        )
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def supervisor_show_addresses() -> list[Address]:
    """The user's saved addresses."""
    return [
        Address(
            name=text(a.get("name")),
            street_address=text(a.get("street_address")),
            city=text(a.get("city")),
            state=text(a.get("state")),
            country=text(a.get("country")),
            zip_code=text(number(a.get("zip_code"))),
        )
        for a in call("supervisor", "show_addresses", {})
    ]


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def supervisor_show_payment_cards() -> list[Card]:
    """The user's payment cards. Apps keep their own card ids (see each app)."""
    return [
        Card(
            card_name=text(c.get("card_name")),
            owner_name=text(c.get("owner_name")),
            card_number=text(number(c.get("card_number"))),
            expiry_year=number(c.get("expiry_year")),
            expiry_month=number(c.get("expiry_month")),
        )
        for c in call("supervisor", "show_payment_cards", {})
    ]


@clauz3.requires(
    lambda answer, status: status == "success" or status == "fail",
    message='status must be "success" or "fail"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def complete_task(answer: str, status: str) -> None:
    """Finish the task. ``answer`` is "" unless the task asks a question.

    Give just the answer (a number, a name, or comma-separated names). Use
    ``status="fail"`` only if the task cannot be done.
    """
    arguments: dict[str, object] = {"status": status}
    if answer != "":
        arguments["answer"] = answer
    call("supervisor", "complete_task", arguments)


@clauz3.requires(
    lambda app, api, arguments_json: (
        app
        in (
            "api_docs",
            "supervisor",
            "amazon",
            "phone",
            "file_system",
            "spotify",
            "venmo",
            "gmail",
            "splitwise",
            "simple_note",
            "todoist",
        )
    ),
    message="app must be a public AppWorld app",
)
@clauz3.requires(
    lambda app, api, arguments_json: not api.startswith("download_"),
    message="download_* APIs write files and are not read APIs",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def read_other_api(app: str, api: str, arguments_json: str) -> str:
    """Call a read-only (GET) API that has no typed function; return JSON text.

    Prefer the typed functions. Look APIs up with
    ``read_other_api("api_docs", "show_api_descriptions", '{"app_name": "venmo"}')``.
    ``arguments_json`` is a JSON object; omit ``access_token``.
    """
    arguments = json.loads(arguments_json)
    require(isinstance(arguments, dict), "arguments_json must be a JSON object")
    return json.dumps(call(app, api, arguments, READ_METHODS))


@deal.has()
@clauz3.trusted
def format_cents(amount_cents: int) -> str:
    """Cents as a plain decimal answer: ``format_cents(1250)`` is ``"12.50"``.

    Use it to report money; ``str()`` of a float is outside the proved subset.
    """
    sign = "-" if amount_cents < 0 else ""
    return f"{sign}{abs(amount_cents) // 100}.{abs(amount_cents) % 100:02d}"


@deal.has()
@clauz3.trusted
def json_get(text: str, path: str) -> str:
    """Read a value from JSON text by a dotted path of keys and list indexes.

    ``json_get('{"a": [{"b": "x"}]}', "a.0.b")`` returns ``'x'``. Strings come
    back as-is; other values as JSON text.
    """
    value = json.loads(text)
    for part in path.split(".") if path else []:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value if isinstance(value, str) else json.dumps(value)


@deal.has()
@clauz3.trusted
def json_items(text: str) -> list[str]:
    """Split JSON list text into one JSON text per element (strings as-is)."""
    value = json.loads(text)
    if not isinstance(value, list):
        raise ValueError("text must be a JSON list")
    return [v if isinstance(v, str) else json.dumps(v) for v in value]
