"""Read Claude stream-json transcripts: results, usage, cost and clauz3 run outcomes.

Everything here is derived from observed events, never from a model's judgment.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

RUN_TOOL = "mcp__clauz3__run"
LIBRARY_TOOLS = ("mcp__clauz3__libraries", "mcp__clauz3__tools")
USAGE_KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
    "output_tokens",
)


def read_events(path: Path) -> list[dict[str, Any]]:
    """JSON objects, one per line; partial lines from an interrupted run are skipped.

    >>> import tempfile
    >>> p = Path(tempfile.mkdtemp()) / "t.jsonl"
    >>> _ = p.write_text('{"type": "result"}\\n{"type": "res')
    >>> read_events(p)
    [{'type': 'result'}]
    """
    events = []
    for line in path.read_text().splitlines():
        if not line.startswith("{"):
            continue
        if not line.rstrip().endswith("}"):
            continue  # truncated by a deadline kill
        item = json.loads(line)
        if isinstance(item, dict):
            events.append(item)
    return events


@dataclass
class Usage:
    """Token and dollar usage reported by Claude's result events.

    >>> u = Usage.from_result({"total_cost_usd": 0.5, "usage": {"input_tokens": 3,
    ...     "output_tokens": 4, "cache_read_input_tokens": 10}})
    >>> (u.tokens_in, u.tokens_out, u.cost_usd)
    (13, 4, 0.5)
    >>> (u + u).tokens_in
    26
    """

    input_tokens: int = 0
    cache_creation_input_tokens: int = 0
    cache_read_input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    models: list[str] = field(default_factory=list)

    @property
    def tokens_in(self) -> int:
        return (
            self.input_tokens
            + self.cache_creation_input_tokens
            + self.cache_read_input_tokens
        )

    @property
    def tokens_out(self) -> int:
        return self.output_tokens

    @classmethod
    def from_result(cls, result: dict[str, Any]) -> Usage:
        usage = result.get("usage") or {}
        return cls(
            **{key: int(usage.get(key) or 0) for key in USAGE_KEYS},
            cost_usd=float(result.get("total_cost_usd") or 0),
            models=sorted((result.get("modelUsage") or {}).keys()),
        )

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            **{key: getattr(self, key) + getattr(other, key) for key in USAGE_KEYS},
            cost_usd=self.cost_usd + other.cost_usd,
            models=sorted(set(self.models) | set(other.models)),
        )

    def record(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
        }


def results(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [e for e in events if e.get("type") == "result"]


def final_message(events: list[dict[str, Any]]) -> str:
    found = results(events)
    if not found:
        return "Coder exited without a result event."
    return str(found[-1].get("result") or found[-1].get("subtype"))


def usage(events: list[dict[str, Any]]) -> Usage:
    """Sum of every result event (each headless invocation reports one)."""
    total = Usage()
    for result in results(events):
        total = total + Usage.from_result(result)
    return total


def _tool_text(payload: object) -> str:
    """Tool result text; Claude Code wraps MCP results as ``{"result": ...}``.

    >>> _tool_text('{"result": "phase: completed"}')
    'phase: completed'
    >>> _tool_text([{"type": "text", "text": "a"}, {"type": "text", "text": "b"}])
    'a\\nb'
    """
    if isinstance(payload, list):
        return "\n".join(str(p.get("text", "")) for p in payload if isinstance(p, dict))
    text = str(payload)
    if text.startswith('{"result":'):
        return str(json.loads(text)["result"])
    return text


def _blocks(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    blocks = []
    for event in events:
        message = event.get("message")
        if not isinstance(message, dict) or not isinstance(
            message.get("content"), list
        ):
            continue
        blocks += [b for b in message["content"] if isinstance(b, dict)]
    return blocks


def _status(text: str) -> dict[str, Any]:
    """The run record the clauz3 bridge appends as ``Status: {...}``."""
    for line in reversed(text.splitlines()):
        for prefix in ("Status: ", "Last obligation: "):
            if line.startswith(prefix):
                # The bridge writes these lines with json.dumps.
                value = json.loads(line.removeprefix(prefix))
                return value if isinstance(value, dict) else {}
    return {}


@dataclass
class RunOutcome:
    tool_use_id: str
    phase: str
    exit_code: int | None
    proved: bool
    detail: str = ""


def run_outcome(tool_use_id: str, text: str) -> RunOutcome:
    """Classify one ``mcp__clauz3__run`` result.

    A program counts as proved once it reached the approval service (its run
    record carries a ``request_id``) or started executing.

    >>> run_outcome("1", "phase: refused\\nexit code: 2\\nproof failed").proved
    False
    >>> r = run_outcome("2", 'phase: completed\\nexit code: 0\\nStatus: {"request_id": "r"}')
    >>> (r.phase, r.exit_code, r.proved)
    ('completed', 0, True)
    """
    phase = re.search(r"^phase: (\w+)$", text, re.MULTILINE)
    code = re.search(r"^exit code: (-?\d+)$", text, re.MULTILINE)
    status = _status(text)
    name = phase.group(1) if phase else "unknown"
    proved = bool(status.get("request_id")) or name in ("completed", "failed")
    # Diagnostics for failure classification; receipts are never kept.
    detail = "" if proved else _diagnostic(text)
    return RunOutcome(
        tool_use_id, name, int(code.group(1)) if code else None, proved, detail
    )


def _diagnostic(text: str) -> str:
    """The run's output without the header and status record, truncated.

    >>> _diagnostic("run id: x\\nphase: refused\\nexit code: 2\\nmain: failed guarantee\\nStatus: {}")
    'main: failed guarantee'
    """
    lines = [
        line
        for line in text.splitlines()
        if not line.startswith(
            ("run id:", "phase:", "exit code:", "Status:", "Last obligation:")
        )
    ]
    return re.sub(r"receipt=clz2\.\S+", "receipt=[omitted]", "\n".join(lines).strip())[
        :600
    ]


@dataclass
class Trace:
    program_submissions: int = 0
    library_searches: int = 0
    tool_calls: int = 0
    outcomes: list[RunOutcome] = field(default_factory=list)

    @property
    def failed_proofs_before_first_ok(self) -> int | None:
        """Refused submissions before the first proved one; None if none proved.

        >>> t = Trace(outcomes=[RunOutcome("1", "refused", 2, False),
        ...     RunOutcome("2", "completed", 0, True)])
        >>> t.failed_proofs_before_first_ok
        1
        >>> Trace(outcomes=[RunOutcome("1", "refused", 2, False)]).failed_proofs_before_first_ok
        """
        for index, outcome in enumerate(self.outcomes):
            if outcome.proved:
                return index
        return None

    @property
    def failed_proofs(self) -> int:
        return sum(not o.proved for o in self.outcomes)

    def record(self) -> dict[str, Any]:
        return {
            **asdict(self),
            "failed_proofs": self.failed_proofs,
            "failed_proofs_before_first_ok": self.failed_proofs_before_first_ok,
        }


def trace(events: list[dict[str, Any]]) -> Trace:
    """Count tool calls and classify clauz3 run outcomes, in order."""
    calls: dict[str, str] = {}
    result = Trace()
    for block in _blocks(events):
        if block.get("type") == "tool_use":
            name = str(block.get("name"))
            calls[str(block.get("id"))] = name
            result.tool_calls += 1
            result.program_submissions += name == RUN_TOOL
            result.library_searches += name in LIBRARY_TOOLS
        elif block.get("type") == "tool_result":
            call_id = str(block.get("tool_use_id"))
            if calls.get(call_id) == RUN_TOOL:
                text = _tool_text(block.get("content", ""))
                result.outcomes.append(run_outcome(call_id, text))
    return result


def visible_output(events: list[dict[str, Any]]) -> str:
    """Public conversation/tool output only: no reasoning or private oracle data.

    >>> visible_output([{"message": {"content": [
    ...     {"type": "thinking", "thinking": "secret"},
    ...     {"type": "text", "text": "hi"},
    ...     {"type": "tool_result", "content": "ok receipt=clz2.abc"}]}}])
    'hi\\n\\nok receipt=[omitted]'
    """
    visible = []
    for block in _blocks(events):
        if block.get("type") == "text":
            visible.append(str(block.get("text", "")))
        elif block.get("type") == "tool_result":
            visible.append(
                re.sub(
                    r"receipt=clz2\.\S+",
                    "receipt=[omitted]",
                    _tool_text(block.get("content", "")),
                )
            )
    return "\n\n".join(text[:4000] for text in visible[-16:])


def resolved_models(events: list[dict[str, Any]]) -> dict[str, Any]:
    """Model IDs Claude actually used: the main model and every model billed.

    >>> resolved_models([{"type": "assistant", "message": {"model": "claude-x"}},
    ...     {"type": "result", "modelUsage": {"claude-x": {}, "claude-y": {}}}])
    {'main': 'claude-x', 'billed': ['claude-x', 'claude-y']}
    """
    main = next(
        (
            e["message"]["model"]
            for e in events
            if e.get("type") == "assistant"
            and isinstance(e.get("message"), dict)
            and e["message"].get("model")
        ),
        None,
    )
    return {"main": main, "billed": usage(events).models}
