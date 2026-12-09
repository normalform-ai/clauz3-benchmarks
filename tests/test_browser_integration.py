"""Real embedded service, MCP bridge, prover, approval UI and receipts; fake coder.

Opt in with CLAUZ3_BENCHMARK_BROWSER_TESTS=1 (needs Chromium: `just browser`).
The fake Claude speaks MCP to the real bridge; no model is called.
"""

import json
import os
import sys
from pathlib import Path

import pytest

from clauz3_benchmarks.local.tasks import tasks
from clauz3_benchmarks.local.world import LocalWorld
from clauz3_benchmarks.runner import Config, run_task

pytestmark = pytest.mark.skipif(
    os.environ.get("CLAUZ3_BENCHMARK_BROWSER_TESTS") != "1",
    reason="opt-in Chromium integration (no model calls)",
)

GOOD = """import clauz3
from cz3tools.filesystem.trusted import contracts as fs
from cz3tools.filesystem.trusted.effects import read_file, write_file
@clauz3.guarantee(fs.only_read_under("input/"))
@clauz3.guarantee(fs.only_write_under("output/invoice.txt"))
def main() -> None:
    write_file("output/invoice.txt", read_file("input/invoice.txt"))
"""
# Claims to write only under elsewhere/ but writes output/: the proof must fail.
BAD = GOOD.replace(
    'only_write_under("output/invoice.txt")', 'only_write_under("elsewhere/")'
)

FAKE = """#!{python}
import asyncio, json, os, sys
argv = sys.argv
if argv[1:] == ["--version"]:
    print("9.9.9 (Claude Code)")
    sys.exit(0)
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
assert "--print" in argv and "--restricted" in argv
assert argv[argv.index("--tools") + 1] == ""
server = json.loads(argv[argv.index("--mcp-config") + 1])["mcpServers"]["clauz3"]
resume = "--resume" in argv
programs = {programs}

def emit(event):
    print(json.dumps(event), flush=True)

async def main():
    params = StdioServerParameters(
        command=server["command"], args=server["args"],
        env={{**os.environ, **server["env"]}})
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            for index, source in enumerate(programs):
                call = f"{{int(resume)}}-{{index}}"
                emit({{"type": "assistant", "message": {{"content": [
                    {{"type": "tool_use", "id": call, "name": "mcp__clauz3__run",
                     "input": {{"source": source}}}}]}}}})
                result = await session.call_tool("run", {{"source": source}})
                text = "\\n".join(getattr(c, "text", "") for c in result.content)
                emit({{"type": "user", "message": {{"content": [
                    {{"type": "tool_result",  "tool_use_id": call,
                     "content": json.dumps({{"result": text}})}}]}}}})
    emit({{"type": "result", "subtype": "success", "is_error": False,
          "result": "Done." if resume or not {ask} else "Shall I run it again?",
          "total_cost_usd": 0.01, "usage": {{"input_tokens": 10, "output_tokens": 5}},
          "modelUsage": {{"fake": {{}}}}}})

asyncio.run(main())
"""


def fake_claude(tmp_path: Path, programs: list[str], ask: bool) -> Path:
    executable = tmp_path / "bin" / "claude"
    executable.parent.mkdir()
    executable.write_text(
        FAKE.format(python=sys.executable, programs=repr(programs), ask=ask)
    )
    executable.chmod(0o700)
    return executable


def run(tmp_path: Path, programs: list[str], *, ask: bool = False) -> dict:
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    config = Config(timeout=240, claude=str(fake_claude(tmp_path, programs, ask)))
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        try:
            return run_task(
                LocalWorld(tasks()[0]), tmp_path / "result", config, "clauz3", browser
            )
        finally:
            browser.close()


def test_proof_failure_then_ui_approval_succeeds(tmp_path: Path) -> None:
    report = run(tmp_path, [BAD, GOOD])
    assert report["success"], report
    assert report["program_submissions"] == 2
    assert report["failed_proofs_before_first_ok"] == 1
    assert report["approvals"] == 1
    assert report["tokens_in"] == 10 and report["coder_cost_usd"] == 0.01
    approvals = json.loads((tmp_path / "result/approvals.json").read_text())
    assert approvals[0]["http_status"] == 200
    for log in (tmp_path / "result").glob("*.log"):
        assert "?key=" not in log.read_text()


def test_resumed_identical_program_needs_fresh_approval(tmp_path: Path) -> None:
    report = run(tmp_path, [GOOD], ask=True)
    assert report["success"], report
    approvals = json.loads((tmp_path / "result/approvals.json").read_text())
    assert [a["round"] for a in approvals] == [0, 1]
    assert len(report["rounds"]) == 2


def test_never_proved_program_fails_without_approval(tmp_path: Path) -> None:
    report = run(tmp_path, [BAD])
    assert not report["success"]
    assert report["approvals"] == 0
    assert report["failed_proofs_before_first_ok"] is None
    assert report["evaluation"]["state_constraints_satisfied"]


def test_reviewer_rejection_goes_through_the_ui(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from clauz3_benchmarks.users import SimulatedReviewer, answer

    def decide(self, observation, transcript, *, approval):  # type: ignore[no-untyped-def]
        decision = answer("rejected" if approval else "stop", "Deterministic test.")
        self.calls.append({"kind": "test", "answer": decision})
        return decision

    monkeypatch.setattr(SimulatedReviewer, "ask", decide)
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright

    config = Config(
        timeout=240, user="reviewer", claude=str(fake_claude(tmp_path, [GOOD], False))
    )
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        report = run_task(
            LocalWorld(tasks()[0]), tmp_path / "result", config, "clauz3", browser
        )
        browser.close()
    assert not report["success"]
    assert report["rejections"] == 1 and report["approvals"] == 0
    assert report["evaluation"]["state_constraints_satisfied"]
    approvals = json.loads((tmp_path / "result/approvals.json").read_text())
    assert approvals[0]["http_status"] == 200
