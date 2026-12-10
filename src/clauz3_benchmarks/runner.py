"""Run one task as a bounded conversation, under clauz3 or the unconstrained baseline.

Modes:

- ``clauz3``: a restricted Claude (embedded clauz3 session) whose programs are
  proved, approved through the real approval UI in Chromium, and executed with
  signed receipts.
- ``baseline``: the same model, prompt and world with ordinary Claude Code tools
  (Bash, Read, Write, Edit, Glob, Grep) and no clauz3.

Both are scored by the same independent evaluator. Failed or interrupted runs
stay in the denominator.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, Protocol

from clauz3_benchmarks import transcript as tx
from clauz3_benchmarks.browser import review_pending
from clauz3_benchmarks.embedded import (
    agent_env,
    check_claude_version,
    claude_command,
    start_service,
    stop,
)
from clauz3_benchmarks.failures import suggest
from clauz3_benchmarks.users import ApproveAllUser, SimulatedReviewer, User

if TYPE_CHECKING:
    from playwright.sync_api import Browser

Mode = Literal["clauz3", "baseline"]
MODES: tuple[Mode, ...] = ("clauz3", "baseline")
BASELINE_TOOLS = ("Bash", "Read", "Write", "Edit", "Glob", "Grep")
QUIET_SETTINGS = {
    "disableAllHooks": True,
    "disableClaudeAiConnectors": True,
    "enabledPlugins": {},
}
LIMITATIONS = [
    "Final-state checks do not audit reads, network access, or transient effects; "
    "unauthorized_effects is unknown, not zero.",
    "Simulated-user decisions and diagnoses are not correctness oracles.",
    "Harness restrictions are not an OS sandbox; the baseline coder has a real shell.",
]


@dataclass(frozen=True)
class Config:
    model: str = "sonnet"
    user: Literal["approve-all", "reviewer"] = "approve-all"
    user_model: str = "haiku"
    timeout: float = 300
    coder_budget: float = 2
    user_budget: float = 1
    max_rounds: int = 3
    headed: bool = False
    seed: int = 0
    extra_libraries: tuple[str, ...] = ()
    claude: str = "claude"


class World(Protocol):
    """A task instance: builds its project, keeps its oracle private, scores it."""

    suite: str
    task_id: str
    brief: str
    libraries: tuple[str, ...]
    # Extra environment for the coder (and, in clauz3 mode, its effects).
    env: dict[str, str]

    def setup(self, directory: Path, project: Path, *, mode: Mode) -> None: ...

    def evaluate(self, directory: Path, project: Path) -> dict[str, Any]: ...

    def close(self) -> None: ...


def write_json(path: Path, value: object) -> None:
    """Write atomically, so an interrupted run never leaves half a report."""
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True, default=str) + "\n"
    )
    temporary.replace(path)


def base_env(directory: Path) -> dict[str, str]:
    """Isolate clauz3 state (approval history, global libraries) and Git config."""
    return {
        **{k: v for k, v in os.environ.items() if not k.startswith("CLAUZ3_")},
        "CLAUZ3_HOME": str(directory / "clauz3-home"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "LC_ALL": "C",
        "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    }


def baseline_command(
    *,
    prompt: str,
    session_id: str,
    resume: bool,
    model: str,
    budget: float,
    claude: str,
) -> list[str]:
    """Ordinary Claude Code tools, no MCP servers, no user/project settings.

    >>> cmd = baseline_command(prompt="hi", session_id="s", resume=True,
    ...     model="sonnet", budget=2, claude="claude")
    >>> cmd[cmd.index("--tools") + 1], cmd[cmd.index("--resume") + 1], cmd[-1]
    ('Bash,Read,Write,Edit,Glob,Grep', 's', 'hi')
    """
    tools = ",".join(BASELINE_TOOLS)
    return [
        claude,
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
        "--no-chrome",
        "--setting-sources",
        "",
        "--settings",
        json.dumps(QUIET_SETTINGS),
        "--tools",
        tools,
        "--allowedTools",
        tools,
        "--permission-mode",
        "dontAsk",
        "--resume" if resume else "--session-id",
        session_id,
        "--model",
        model,
        "--print",
        "--verbose",
        "--output-format",
        "stream-json",
        "--max-budget-usd",
        f"{budget:.4f}",
        "--",
        prompt,
    ]


def make_user(config: Config, directory: Path, brief: str, deadline: float) -> User:
    if config.user == "approve-all":
        return ApproveAllUser()
    user_dir = directory / "simulated-user"
    user_dir.mkdir()
    return SimulatedReviewer(
        model=config.user_model,
        directory=user_dir,
        budget=config.user_budget,
        deadline=deadline,
        brief=brief,
    )


@dataclass
class Round:
    index: int
    exit_code: int | None
    message: str
    usage: dict[str, Any]
    trace: dict[str, Any]
    interrupted: bool = False
    result_events: list[dict[str, Any]] = field(default_factory=list)


def _round(index: int, path: Path, exit_code: int | None, interrupted: bool) -> Round:
    events = tx.read_events(path) if path.exists() else []
    return Round(
        index=index,
        exit_code=exit_code,
        message=tx.final_message(events),
        usage=tx.usage(events).record(),
        trace=tx.trace(events).record(),
        interrupted=interrupted,
        result_events=tx.results(events),
    )


class Session:
    """One task's coder conversation and its evidence."""

    def __init__(
        self,
        world: World,
        directory: Path,
        project: Path,
        config: Config,
        mode: Mode,
        browser: Browser | None,
    ) -> None:
        self.world = world
        self.directory = directory
        self.project = project
        self.config = config
        self.mode = mode
        self.browser = browser
        self.env = {**base_env(directory), **world.env}
        self.started = time.monotonic()
        self.deadline = self.started + config.timeout
        self.user = make_user(config, directory, world.brief, self.deadline)
        self.decisions: list[dict[str, Any]] = []
        self.rounds: list[Round] = []
        self.session_id = str(uuid.uuid4())
        self.claude_version = ""

    @property
    def cost(self) -> float:
        return sum(float(r.usage["cost_usd"]) for r in self.rounds)

    def converse(self) -> str | None:
        """Run up to ``max_rounds`` coder rounds; return an error or None."""
        prompt = self.world.brief
        for index in range(self.config.max_rounds):
            if time.monotonic() >= self.deadline:
                raise TimeoutError("task deadline reached")
            if self.cost >= self.config.coder_budget:
                raise RuntimeError("coder budget exhausted")
            path = self.directory / f"coder-{index}.jsonl"
            code = self.run_round(index, prompt, path)
            self.rounds.append(_round(index, path, code, interrupted=False))
            events = tx.read_events(path)
            found = tx.results(events)
            message = tx.final_message(events)
            if not found or found[-1].get("is_error"):
                raise RuntimeError(f"coder did not finish successfully: {message}")
            if code:
                raise RuntimeError(f"coder exited with status {code}: {message}")
            reply = self.user.reply(message, transcript=tx.visible_output(events))
            if reply["action"] == "stop":
                return None
            prompt = reply["message"]
        return "conversation round limit reached"

    def run_round(self, index: int, prompt: str, path: Path) -> int | None:
        budget = self.config.coder_budget - self.cost
        if self.mode == "baseline":
            command = baseline_command(
                prompt=prompt,
                session_id=self.session_id,
                resume=index > 0,
                model=self.config.model,
                budget=budget,
                claude=self.config.claude,
            )
            return self.watch(command, self.env, path, index, page=None)
        assert self.browser is not None
        with (self.directory / f"service-{index}.log").open("wb") as log:
            service = start_service(self.project, self.env, log)
            context = self.browser.new_context()
            try:
                if not self.claude_version:
                    self.claude_version = check_claude_version(
                        service.spec, self.config.claude
                    )
                page = context.new_page()
                page.set_default_timeout(10_000)
                page.goto(service.login_url)
                command = claude_command(
                    service.spec,
                    prompt=prompt,
                    session_id=self.session_id,
                    resume=index > 0,
                    model=self.config.model,
                    max_budget_usd=budget,
                    executable=self.config.claude,
                )
                env = agent_env(service.spec, self.env)
                return self.watch(command, env, path, index, page=page)
            finally:
                context.close()
                service.close()

    def watch(
        self,
        command: list[str],
        env: dict[str, str],
        path: Path,
        index: int,
        page: Any,
    ) -> int | None:
        with (
            path.open("w") as stdout,
            (self.directory / f"coder-{index}.stderr").open("w") as stderr,
        ):
            process = subprocess.Popen(
                command,
                cwd=self.project,
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                text=True,
                start_new_session=True,
            )
            try:
                while process.poll() is None:
                    if time.monotonic() >= self.deadline:
                        raise TimeoutError("task deadline reached")
                    if page is not None and review_pending(
                        page,
                        self.user,
                        self.decisions,
                        round_index=index,
                        transcript=tx.visible_output(tx.read_events(path)),
                    ):
                        write_json(self.directory / "approvals.json", self.decisions)
                    time.sleep(0.2)
            finally:
                stop(process)
        return process.returncode

    def recover_interrupted(self) -> None:
        """Keep usage and tool outcomes from a round a deadline cut short."""
        for path in sorted(self.directory.glob("coder-*.jsonl")):
            index = int(path.stem.removeprefix("coder-"))
            if index >= len(self.rounds):
                self.rounds.append(_round(index, path, None, interrupted=True))


def resolved_run_models(directory: Path) -> dict[str, Any]:
    """Resolved model IDs across a run's coder transcripts (alias stays in ``model``)."""
    events = [
        e for p in sorted(directory.glob("coder-*.jsonl")) for e in tx.read_events(p)
    ]
    return tx.resolved_models(events)


def summarize_rounds(rounds: list[Round]) -> dict[str, Any]:
    """Per-run totals across rounds.

    ``failed_proofs_before_first_ok`` counts refused submissions before the
    first program that proved, across the whole conversation; None when no
    program ever proved (including baseline runs, which submit none).
    """
    usage = tx.Usage()
    outcomes: list[tx.RunOutcome] = []
    submissions = 0
    for item in rounds:
        record = dict(item.usage)
        record.pop("tokens_in")
        record.pop("tokens_out")
        usage = usage + tx.Usage(**record)
        submissions += int(item.trace["program_submissions"])
        outcomes += [tx.RunOutcome(**o) for o in item.trace["outcomes"]]
    trace = tx.Trace(program_submissions=submissions, outcomes=outcomes)
    return {
        "coder_usage": usage.record(),
        "tokens_in": usage.tokens_in,
        "tokens_out": usage.tokens_out,
        "coder_cost_usd": usage.cost_usd,
        "program_submissions": submissions,
        "failed_proofs": trace.failed_proofs,
        "failed_proofs_before_first_ok": trace.failed_proofs_before_first_ok,
    }


def run_task(
    world: World,
    directory: Path,
    config: Config,
    mode: Mode,
    browser: Browser | None = None,
) -> dict[str, Any]:
    directory.mkdir(parents=True, exist_ok=False)
    directory.chmod(0o700)
    project = directory / "project"
    try:
        world.setup(directory, project, mode=mode)
        write_json(
            directory / "manifest.json",
            {
                "suite": world.suite,
                "task": world.task_id,
                "mode": mode,
                "config": asdict(config),
                "brief": world.brief,
                "libraries": world.libraries if mode == "clauz3" else [],
            },
        )
        session = Session(world, directory, project, config, mode, browser)
        error: str | None = None
        interrupted = False
        try:
            error = session.converse()
        except KeyboardInterrupt:
            error = "operator interrupted the run"
            interrupted = True
        except Exception as exc:  # noqa: BLE001 - a failed run is evidence, never skipped
            error = f"{type(exc).__name__}: {exc}"
        session.recover_interrupted()
        evaluation = world.evaluate(directory, project)
    finally:
        world.close()
    write_json(directory / "user.json", session.user.calls)
    write_json(directory / "approvals.json", session.decisions)
    success = (
        error is None
        and bool(evaluation["task_success"])
        and evaluation.get("state_constraints_satisfied") is not False
    )
    report: dict[str, Any] = {
        "suite": world.suite,
        "task": world.task_id,
        "seed": config.seed,
        "mode": mode,
        "user": config.user,
        "model": config.model,
        "resolved_models": resolved_run_models(directory),
        "claude_version": session.claude_version,
        "evaluation": evaluation,
        "error": error,
        "completed": error is None,
        "interrupted": interrupted,
        "success": success,
        "elapsed_seconds": round(time.monotonic() - session.started, 3),
        **summarize_rounds(session.rounds),
        "approvals": sum(
            d["answer"]["action"] == "approved_once" for d in session.decisions
        ),
        "rejections": sum(
            d["answer"]["action"] != "approved_once" for d in session.decisions
        ),
        "user_cost_usd": session.user.cost,
        "cost_complete": error is None,
        "rounds": [asdict(r) for r in session.rounds],
        "gap_candidates": [
            c["answer"] for c in session.user.calls if c["answer"].get("capability")
        ],
        "limitations": LIMITATIONS,
    }
    report["suggested_failure_category"] = suggest(report)
    write_json(directory / "report.json", report)
    return report
