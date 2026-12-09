"""AppWorld HTTP protocol shared by the trusted effects and the baseline helper.

Standard library only. Calls the AppWorld API server named by the
``CZ3BENCH_APPWORLD_URL`` environment variable, looks each API up in AppWorld's
own public documentation (so private/admin APIs are unreachable), and logs in
with the supervisor's stored credentials when an API needs an access token:
the caller never handles passwords or tokens.
"""

import json
import os
from typing import Any
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen

URL_ENV = "CZ3BENCH_APPWORLD_URL"
TIMEOUT_SECONDS = 60
READ_METHODS = ("GET",)
WRITE_METHODS = ("POST", "PUT", "PATCH", "DELETE")
# AppWorld's apps reachable by agents; "admin" and private APIs never are.
PUBLIC_APPS = (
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
_tokens: dict[str, str] = {}


class AppWorldError(RuntimeError):
    pass


def _http(
    method: str, path: str, data: dict[str, Any], token: str | None, form: bool
) -> Any:
    base = os.environ[URL_ENV].rstrip("/")
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    url = base + path
    body = None
    if method in ("GET", "DELETE"):
        if data:
            url += "?" + urlencode(data, doseq=True)
    elif form:
        body = urlencode(data).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    else:
        body = json.dumps(data).encode()
        headers["Content-Type"] = "application/json"
    request = Request(url, data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310
            text = response.read().decode()
    except HTTPError as error:
        # The API's own failure message is the useful diagnostic.
        raise AppWorldError(
            f"{method} {path}: {error.code} {error.read().decode()}"
        ) from None
    return json.loads(text) if text else None


def api_doc(app: str, api: str) -> dict[str, Any]:
    """AppWorld's public documentation for one API."""
    if app not in PUBLIC_APPS:
        raise AppWorldError(f"unknown or non-public app {app!r}")
    doc = _http(
        "GET", "/api_docs/api_doc", {"app_name": app, "api_name": api}, None, False
    )
    if not isinstance(doc, dict) or "method" not in doc:
        raise AppWorldError(f"no public API {app}.{api}: {doc}")
    return doc


def _login(app: str) -> str:
    if app not in _tokens:
        profile = call("supervisor", "show_profile", {})
        passwords = call("supervisor", "show_account_passwords", {})
        assert isinstance(profile, dict) and isinstance(passwords, list)
        password = next(p["password"] for p in passwords if p["account_name"] == app)
        username = profile["phone_number"] if app == "phone" else profile["email"]
        result = call(app, "login", {"username": username, "password": password})
        assert isinstance(result, dict)
        _tokens[app] = result["access_token"]
    return _tokens[app]


def call(
    app: str,
    api: str,
    arguments: dict[str, Any],
    methods: tuple[str, ...] = (*READ_METHODS, *WRITE_METHODS),
) -> Any:
    """Call ``app.api`` with keyword ``arguments``; return the decoded JSON response.

    ``methods`` restricts which HTTP methods the API may use, so a read-only
    caller can never reach a mutating API.
    """
    doc = api_doc(app, api)
    method = doc["method"].upper()
    if method not in methods:
        raise AppWorldError(f"{app}.{api} uses {method}; allowed here: {methods}")
    data = dict(arguments)
    path = doc["path"]
    for name in list(data):
        if "{" + name + "}" in path:
            path = path.replace("{" + name + "}", quote(str(data.pop(name)), safe=""))
    names = {p["name"] for p in doc["parameters"]}
    token = data.pop("access_token", None)
    if token is None and "access_token" in names:
        token = _login(app)
    # The server documents paths relative to the app; tolerate absolute ones.
    full = path if path.startswith(f"/{app}/") else f"/{app}{path}"
    return _http(method, full, data, token, form=path.endswith("auth/token"))
