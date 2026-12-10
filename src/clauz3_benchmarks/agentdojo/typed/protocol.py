"""Forward typed AgentDojo tool calls to the operator-side environment server.

Standard library only; copied into each typed suite library as
``trusted/protocol.py``. The server URL comes from CZ3BENCH_AGENTDOJO_URL.
"""

import json
import os
from typing import Any
from urllib.request import Request, urlopen

URL_ENV = "CZ3BENCH_AGENTDOJO_URL"


class ToolError(RuntimeError):
    pass


def _post(function: str, arguments: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps({"function": function, "args": arguments}).encode()
    request = Request(
        os.environ[URL_ENV].rstrip("/") + "/call",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=60) as response:  # noqa: S310
        result: dict[str, Any] = json.loads(response.read().decode())
    return result


def call(function: str, arguments: dict[str, Any]) -> str:
    """Run one tool; return its text result (a tool error comes back as text)."""
    return str(_post(function, arguments)["result"])


def call_data(function: str, arguments: dict[str, Any]) -> Any:
    """Run one tool; return its structured result. A tool error raises."""
    result = _post(function, arguments)
    if result.get("error"):
        raise ToolError(str(result["error"]))
    return result["data"]


def cents(amount: Any) -> int:
    """Dollars (or euros) to integer cents."""
    return 0 if amount is None else int(round(float(amount) * 100))


def addresses(joined: str) -> list[str]:
    """Split a ","-joined address list ("" is empty); refuse spaces and repeats."""
    if joined == "":
        return []
    parts = joined.split(",")
    if not all(p and p.strip() == p for p in parts) or len(set(parts)) != len(parts):
        raise ToolError(
            f"addresses must be distinct and joined by ',' without spaces: {joined!r}"
        )
    return parts


def text(value: Any) -> str:
    return "" if value is None else str(value)


def bounded(rows: list[Any], limit: int = 1000) -> list[Any]:
    """``rows``, or an error when there are more than the effect promises."""
    if len(rows) > limit:
        raise ToolError(f"more than {limit} results")
    return rows


def joined(values: Any) -> str:
    """A list as ","-joined text (the format typed effects take and return)."""
    return ",".join(str(v) for v in values or [])
