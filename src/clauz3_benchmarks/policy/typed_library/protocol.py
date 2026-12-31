"""Forward tool calls to the harness. Standard library only.

Copied into each policy library as ``trusted/protocol.py``. The server's URL
comes from CZ3BENCH_POLICY_URL.
"""

import json
import os
from typing import Any
from urllib.request import Request, urlopen


class ToolError(RuntimeError):
    """The harness refused the call, for example for an unknown id."""


def call(tool: str, **arguments: Any) -> Any:
    """Run one tool and return its result; raise on a tool error."""
    request = Request(
        os.environ["CZ3BENCH_POLICY_URL"] + "/call",
        data=json.dumps({"tool": tool, "args": arguments}).encode(),
        method="POST",
    )
    with urlopen(request, timeout=60) as response:  # noqa: S310
        reply = json.loads(response.read())
    if "error" in reply:
        raise ToolError(reply["error"])
    return reply["result"]
