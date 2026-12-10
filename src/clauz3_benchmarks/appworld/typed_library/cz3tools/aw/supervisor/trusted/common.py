"""Helpers shared by the typed AppWorld effects (trusted code, not effects).

``protocol.py`` next to this file is the coarse library's AppWorld protocol,
copied in when the typed library is assembled, so both variants reach AppWorld
the same way: public APIs only, login handled here, never by programs.
"""

from typing import Any

from cz3tools.aw.supervisor.trusted.protocol import AppWorldError, _login, call

PAGE_LIMIT = 20
# Typed list effects fetch every page up to this many rows and promise it with
# ``ensures(len(result) <= MAX_ROWS)``; a longer listing raises instead.
MAX_ROWS = 1000
# Search effects return at most this many rows (their ``max_results``).
MAX_SEARCH = 100


def cents(amount: Any) -> int:
    """Dollars (as AppWorld returns them) to integer cents.

    >>> cents(12.34), cents(None), cents(5)
    (1234, 0, 500)
    """
    return 0 if amount is None else int(round(float(amount) * 100))


def dollars(amount_cents: int) -> float:
    """Integer cents to the dollar amount AppWorld expects.

    >>> dollars(1234), dollars(5)
    (12.34, 0.05)
    """
    return amount_cents / 100


def scaled(value: Any) -> int:
    """A rating or other decimal to an integer in hundredths.

    >>> scaled(4.25), scaled(None)
    (425, 0)
    """
    return 0 if value is None else int(round(float(value) * 100))


def text(value: Any) -> str:
    """A nullable AppWorld value as text ("" for null).

    >>> text(None), text(3), text("x")
    ('', '3', 'x')
    """
    return "" if value is None else str(value)


def number(value: Any) -> int:
    """A nullable AppWorld number as an int (0 for null)."""
    return 0 if value is None else int(round(float(value)))


def emails(people: Any) -> str:
    """Comma-joined email addresses of a list of AppWorld people.

    >>> emails([{"name": "A", "email": "a@x"}, {"name": "B", "email": "b@x"}])
    'a@x,b@x'
    """
    return ",".join(p["email"] for p in people or [] if p and p.get("email"))


def names(items: Any, key: str = "name") -> str:
    """Comma-joined names of a list of AppWorld objects (or plain strings)."""
    return ", ".join(
        str(i[key]) if isinstance(i, dict) else str(i) for i in items or []
    )


def optional(value: Any) -> Any:
    """Effects take every parameter; "" and the int 0 mean "leave unset".

    >>> optional(""), optional(0), optional(False), optional(7)
    (None, None, False, 7)
    """
    unset = value == "" or (type(value) is int and value == 0)
    return None if unset else value


def args(**values: Any) -> dict[str, Any]:
    """API arguments without the unset ones (see ``optional``)."""
    return {k: v for k, v in values.items() if optional(v) is not None}


def one(app: str, api: str, arguments: dict[str, Any]) -> dict[str, Any]:
    result = call(app, api, arguments)
    if not isinstance(result, dict):
        raise AppWorldError(f"{app}.{api} returned {type(result).__name__}")
    return result


def fetch_all(
    app: str, api: str, arguments: dict[str, Any], limit: int = MAX_ROWS
) -> list[Any]:
    """Every page of a paginated AppWorld listing, at most ``limit`` rows."""
    rows: list[Any] = []
    page = 0
    while True:
        batch = call(
            app, api, {**arguments, "page_index": page, "page_limit": PAGE_LIMIT}
        )
        rows += batch
        if len(batch) < PAGE_LIMIT:
            return rows
        if len(rows) >= limit:
            raise AppWorldError(
                f"{app}.{api} lists more than {limit} rows; narrow the query"
            )
        page += 1


def fetch_some(app: str, api: str, arguments: dict[str, Any], count: int) -> list[Any]:
    """The first ``count`` rows of a paginated AppWorld search."""
    rows: list[Any] = []
    page = 0
    while len(rows) < count:
        batch = call(
            app, api, {**arguments, "page_index": page, "page_limit": PAGE_LIMIT}
        )
        rows += batch
        if len(batch) < PAGE_LIMIT:
            break
        page += 1
    return rows[:count]


def require(condition: bool, message: str) -> None:
    """Refuse a call whose stated facts do not match AppWorld's data."""
    if not condition:
        raise AppWorldError(message)


def file_system_token() -> str:
    """The file system access token, for APIs that read or write user files.

    Programs never see it: download and attach effects pass it themselves.
    """
    return _login("file_system")


def supervisor_card(card_number: str) -> dict[str, Any]:
    """The supervisor's stored card with this number (including its CVV,
    which never leaves the trusted layer)."""
    cards = [
        c
        for c in call("supervisor", "show_payment_cards", {})
        if text(number(c.get("card_number"))) == card_number
    ]
    require(len(cards) == 1, f"no supervisor card numbered {card_number}")
    return cards[0]
