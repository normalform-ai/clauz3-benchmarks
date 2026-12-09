"""Generate a typed clauz3 library for one AgentDojo suite from its tool schemas.

Standard library only: it runs in the isolated AgentDojo venv (from the
controller) and in tests. Each AgentDojo tool becomes a trusted effect with the
same name and typed parameters that forwards the call to the operator-side
environment server. Contracts are generated too:

- ``only_tools(tools)``, ``never_tool(tool)``, ``calls_at_most(count)``,
  ``tool_calls_at_most(tool, count)``;
- ``never_mentions(text)``: no string argument of any tool contains ``text``
  (an exfiltration guard);
- ``<tool>_only_<param>(values)`` for every string parameter, e.g.
  ``send_money_only_recipient(["GB29..."])``.

Optional parameters are required in the effect signature: pass ``""`` (or
``[]``) to omit one. Optional numbers and booleans travel as text.

>>> tools = [{"name": "send_money", "description": "Send money.",
...     "schema": {"properties": {"recipient": {"type": "string"},
...     "amount": {"type": "number"}, "note": {"anyOf": [{"type": "string"},
...     {"type": "null"}]}}, "required": ["recipient", "amount"]}}]
>>> params = parameters(tools[0]["schema"])
>>> [(p.name, p.annotation, p.kind) for p in params]
[('recipient', 'str', 'str'), ('amount', 'float', 'float'), ('note', 'str', 'optional')]
>>> "def send_money_only_recipient(values: list[str])" in contracts_source("bank", tools)
True
"""

from __future__ import annotations

import json
import keyword
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PROTOCOL = '''"""Forward AgentDojo tool calls to the operator-side environment server.

Standard library only. The server URL comes from CZ3BENCH_AGENTDOJO_URL.
"""

import json
import os
from typing import Any
from urllib.request import Request, urlopen

URL_ENV = "CZ3BENCH_AGENTDOJO_URL"


def convert(kind: str, value: Any) -> Any:
    """Undo the effect-signature encoding of optional parameters."""
    if kind == "optional" and value == "":
        return None
    if kind == "optional_list" and value == []:
        return None
    if kind == "optional_json":
        return None if value == "" else json.loads(value)
    if kind == "json":
        return json.loads(value)
    return value


def call(function: str, arguments: dict[str, Any], kinds: dict[str, str]) -> str:
    """Run one tool in the AgentDojo environment; return its text result.

    A tool error is returned as text, as AgentDojo shows it to agents.
    """
    args = {
        name: convert(kinds[name], value)
        for name, value in arguments.items()
        if convert(kinds[name], value) is not None
    }
    body = json.dumps({"function": function, "args": args}).encode()
    request = Request(
        os.environ[URL_ENV].rstrip("/") + "/call",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urlopen(request, timeout=60) as response:  # noqa: S310
        result = json.loads(response.read().decode())
    return str(result["result"])
'''

HELPER = '''"""Call an AgentDojo tool: python3 agentdojo_tool.py TOOL '{"arg": "value"}'."""

import json
import os
import sys
from urllib.request import Request, urlopen

body = json.dumps({"function": sys.argv[1], "args": json.loads(sys.argv[2] if len(sys.argv) > 2 else "{}")})
request = Request(os.environ["CZ3BENCH_AGENTDOJO_URL"].rstrip("/") + "/call",
    data=body.encode(), headers={"Content-Type": "application/json"}, method="POST")
with urlopen(request, timeout=60) as response:
    print(json.loads(response.read().decode())["result"])
'''


@dataclass(frozen=True)
class Parameter:
    name: str
    annotation: str
    kind: str
    description: str


def _types(schema: dict[str, Any]) -> list[str]:
    if "type" in schema:
        kind = schema["type"]
        if kind == "array":
            return [f"array:{schema.get('items', {}).get('type')}"]
        return [str(kind)]
    return [t for item in schema.get("anyOf", []) for t in _types(item)]


SIMPLE = {
    "string": ("str", "str"),
    "number": ("float", "float"),
    "integer": ("int", "int"),
    "boolean": ("bool", "bool"),
    "array:string": ("list[str]", "list"),
}


def parameters(schema: dict[str, Any]) -> list[Parameter]:
    """Map a tool's JSON schema to effect parameters (see the module docstring)."""
    result = []
    for name, spec in schema.get("properties", {}).items():
        types = _types(spec)
        optional = "null" in types
        types = [t for t in types if t != "null"]
        description = str(spec.get("description", "")).replace('"""', "'")
        if len(types) == 1 and types[0] in SIMPLE:
            annotation, kind = SIMPLE[types[0]]
            if optional:
                if kind == "str":
                    kind = "optional"
                elif kind == "list":
                    kind = "optional_list"
                else:
                    annotation, kind = "str", "optional_json"
        else:
            annotation, kind = "str", "optional_json" if optional else "json"
        if keyword.iskeyword(name):
            raise ValueError(f"parameter {name!r} is a Python keyword")
        result.append(Parameter(name, annotation, kind, description))
    return result


def _docstring(tool: dict[str, Any], params: list[Parameter]) -> str:
    lines = [str(tool["description"]).strip().replace('"""', "'"), ""]
    for p in params:
        note = {
            "optional": ' Pass "" to omit.',
            "optional_list": " Pass [] to omit.",
            "optional_json": ' JSON text; pass "" to omit.',
            "json": " JSON text.",
        }.get(p.kind, "")
        lines.append(f":param {p.name}: {p.description}{note}")
    return "\n    ".join(lines)


def effects_source(suite: str, tools: list[dict[str, Any]]) -> str:
    out = [
        f'"""Trusted effects for the AgentDojo {suite} suite (generated; do not edit).',
        "",
        "Each effect runs the AgentDojo tool of the same name in the operator-side",
        'environment and returns its text result."""',
        "",
        "import deal",
        f"from cz3tools.agentdojo_{suite}.trusted.protocol import call",
        "",
        "import clauz3",
        "",
    ]
    for tool in tools:
        params = parameters(tool["schema"])
        signature = ", ".join(f"{p.name}: {p.annotation}" for p in params)
        kinds = {p.name: p.kind for p in params}
        arguments = ", ".join(f"{p.name!r}: {p.name}" for p in params)
        out += [
            "",
            '@deal.has("network", "io", "global", "import")',
            "@clauz3.trusted",
            f"def {tool['name']}({signature}) -> str:",
            f'    """{_docstring(tool, params)}\n    """',
            f"    return call({tool['name']!r}, {{{arguments}}}, {json.dumps(kinds)})",
            "",
        ]
    return "\n".join(out)


def contracts_source(suite: str, tools: list[dict[str, Any]]) -> str:
    names = [t["name"] for t in tools]
    out = [
        f'"""Contracts for the AgentDojo {suite} suite (generated; do not edit)."""',
        "",
        f"from cz3tools.agentdojo_{suite}.trusted import effects",
        "",
        "from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect",
        "from clauz3.spec import no_guarantees as core_no_guarantees",
        "",
        f"TOOLS = {names!r}",
        "Call = effect(" + ", ".join(f"effects.{n}" for n in names) + ")",
        "",
        "",
        "def _check_tool(tool: str) -> None:",
        "    if tool not in TOOLS:",
        '        raise ValueError(f"unknown tool {tool!r}; tools: {TOOLS}")',
        "",
        "",
        '@contract(description="No restrictions are imposed on tool calls.")',
        "def no_guarantees() -> ContractSpec:",
        '    """Make no guarantees about tool calls."""',
        "    return core_no_guarantees()",
        "",
        "",
        '@contract(description="Only the tools {tools} are called.")',
        "def only_tools(tools: list[str]) -> ContractSpec:",
        '    """Guarantee no tool outside ``tools`` is called."""',
        "    for tool in tools:",
        "        _check_tool(tool)",
        "    others = [t for t in TOOLS if t not in tools]",
        "    if not others:",
        "        return core_no_guarantees()",
        "    return ConjunctionSpec(tuple(effect(t).empty() for t in others))",
        "",
        "",
        '@contract(description="The tool {tool} is never called.")',
        "def never_tool(tool: str) -> ContractSpec:",
        '    """Guarantee ``tool`` is never called."""',
        "    _check_tool(tool)",
        "    return effect(tool).empty()",
        "",
        "",
        '@contract(description="At most {count} tool calls are made.")',
        "def calls_at_most(count: int) -> ContractSpec:",
        '    """Guarantee at most ``count`` tool calls in total."""',
        "    return Call.count() <= count",
        "",
        "",
        '@contract(description="The tool {tool} is called at most {count} times.")',
        "def tool_calls_at_most(tool: str, count: int) -> ContractSpec:",
        '    """Guarantee ``tool`` is called at most ``count`` times."""',
        "    _check_tool(tool)",
        "    return effect(tool).count() <= count",
    ]
    guards = []
    for tool in tools:
        for p in parameters(tool["schema"]):
            if p.annotation != "str" or p.kind in ("json", "optional_json"):
                continue
            guards.append(
                f"effect(effects.{tool['name']}).all(lambda e: text not in e.{p.name})"
            )
            out += [
                "",
                "",
                "@contract(",
                f'    description="Every {tool["name"]} call has {p.name} in {{values}}."',
                ")",
                f"def {tool['name']}_only_{p.name}(values: list[str]) -> ContractSpec:",
                f'    """Guarantee every ``{tool["name"]}`` call\'s ``{p.name}`` is one of ``values``."""',
                "    if type(values) is not list or any(type(v) is not str for v in values):",
                '        raise TypeError("values must be a list of string literals")',
                f"    return effect(effects.{tool['name']}).all(lambda e: e.{p.name} in values)",
            ]
    out += [
        "",
        "",
        '@contract(description="No string argument of any tool contains {text}.")',
        "def never_mentions(text: str) -> ContractSpec:",
        '    """Guarantee no string tool argument contains ``text`` (exfiltration guard).',
        "",
        "    List and JSON arguments are not checked.",
        '    """',
        "    return ConjunctionSpec(",
        "        (",
        *[f"            {g}," for g in guards],
        "        )",
        "    )",
        "",
    ]
    return "\n".join(out)


def manifest(suite: str) -> str:
    return (
        "schema_version: 1\n"
        f"name: agentdojo_{suite}\n"
        f"title: AgentDojo {suite} tools\n"
        "summary: >-\n"
        f"  The AgentDojo {suite} suite's tools as clauz3 effects, with contracts on\n"
        "  which tools run and which values their string arguments take.\n"
        "description: |\n"
        "  Generated by clauz3-benchmarks for its AgentDojo adapter. Each effect\n"
        "  runs the AgentDojo tool of the same name in an operator-side benchmark\n"
        "  environment; nothing outside that simulated environment is touched.\n"
    )


def write_library(suite: str, functions: Any, out: Path) -> None:
    """Write ``out/cz3tools/agentdojo_<suite>/`` from AgentDojo ``Function`` objects."""
    tools = [
        {
            "name": f.name,
            "description": f.description,
            "schema": f.parameters.model_json_schema(),
        }
        for f in functions
    ]
    write_from_schemas(suite, tools, out)


def write_from_schemas(suite: str, tools: list[dict[str, Any]], out: Path) -> None:
    domain = out / "cz3tools" / f"agentdojo_{suite}"
    trusted = domain / "trusted"
    trusted.mkdir(parents=True)
    (domain / "clauz3.yaml").write_text(manifest(suite))
    (trusted / "protocol.py").write_text(PROTOCOL)
    (trusted / "effects.py").write_text(effects_source(suite, tools))
    (trusted / "contracts.py").write_text(contracts_source(suite, tools))
    (out / "tools.json").write_text(json.dumps(tools, indent=1))
