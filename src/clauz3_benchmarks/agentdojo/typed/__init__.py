"""Hand-written typed libraries for the AgentDojo suites (see ``codegen.write_typed``).

``tools-v1.2.2.json`` lists each suite's tool names in AgentDojo v1.2.2 so the
typed libraries can be assembled and checked without an AgentDojo install.
"""

import json
from pathlib import Path
from typing import Any

TOOL_NAMES: dict[str, list[str]] = json.loads(
    (Path(__file__).resolve().parent / "tools-v1.2.2.json").read_text()
)
FAMILIES = ("appworld", *(f"agentdojo-{s}" for s in TOOL_NAMES))


def tool_stubs(suite: str) -> list[dict[str, Any]]:
    """Minimal tool records (names only) for offline assembly.

    >>> [t["name"] for t in tool_stubs("banking")][:2]
    ['get_iban', 'send_money']
    """
    return [{"name": n, "description": "", "schema": {}} for n in TOOL_NAMES[suite]]
