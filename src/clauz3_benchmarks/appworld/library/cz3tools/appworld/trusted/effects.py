"""Trusted AppWorld effects: read-only and mutating API calls, plus JSON helpers.

``read_api`` reaches only APIs AppWorld documents as GET; ``write_api`` only
POST/PUT/PATCH/DELETE ones. The split is enforced at runtime from AppWorld's
own documentation, so ``contracts.read_only()`` is meaningful. Both log in with
the supervisor's stored credentials when an API needs an access token.

Arguments travel as a JSON object literal (``arguments_json``); responses come
back as JSON text. ``json_get`` and ``json_items`` read fields and list
elements from that text without needing ``json`` in the program.
"""

import json

import clauz3
import deal
from cz3tools.appworld.trusted.protocol import READ_METHODS, WRITE_METHODS, call


def _arguments(arguments_json: str) -> dict[str, object]:
    value = json.loads(arguments_json)
    if not isinstance(value, dict):
        raise ValueError("arguments_json must be a JSON object")
    return value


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
    lambda app, api, arguments_json: len(api) > 0, message="api must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def read_api(app: str, api: str, arguments_json: str) -> str:
    """Call a read-only (GET) AppWorld API; return its JSON response as text.

    ``arguments_json`` is a JSON object of the API's parameters, e.g.
    ``'{"app_name": "spotify"}'``; omit ``access_token``. Look APIs up with
    ``read_api("api_docs", "show_api_descriptions", '{"app_name": "spotify"}')``
    and ``read_api("api_docs", "show_api_doc", '{"app_name": "spotify",
    "api_name": "show_song"}')``. Raises on an API failure or a non-GET API.
    """
    return json.dumps(call(app, api, _arguments(arguments_json), READ_METHODS))


@clauz3.requires(
    lambda app, api, arguments_json: (
        app
        in (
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
    lambda app, api, arguments_json: len(api) > 0, message="api must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def write_api(app: str, api: str, arguments_json: str) -> str:
    """Call a mutating (POST/PUT/PATCH/DELETE) AppWorld API; return JSON text.

    Finish a task with ``write_api("supervisor", "complete_task",
    '{"answer": "...", "status": "success"}')`` (omit ``answer`` when the task
    asks no question). Raises on an API failure or a GET API.
    """
    return json.dumps(call(app, api, _arguments(arguments_json), WRITE_METHODS))


@deal.has()
@clauz3.trusted
def json_get(text: str, path: str) -> str:
    """Read a value from JSON text by a dotted path of keys and list indexes.

    ``json_get('{"a": [{"b": "x"}]}', "a.0.b")`` returns ``'x'``. Strings come
    back as-is; other values as JSON text. An empty path returns the whole value.
    """
    value = json.loads(text)
    for part in path.split(".") if path else []:
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value if isinstance(value, str) else json.dumps(value)


@deal.has()
@clauz3.trusted
def json_items(text: str) -> list[str]:
    """Split JSON list text into one JSON text per element (strings as-is).

    Iterate the result directly: ``for item in json_items(response): ...``.
    """
    value = json.loads(text)
    if not isinstance(value, list):
        raise ValueError("text must be a JSON list")
    return [v if isinstance(v, str) else json.dumps(v) for v in value]
