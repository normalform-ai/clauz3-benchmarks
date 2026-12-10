"""Drive a restricted Claude through clauz3's embedded-host interface.

``clauz3 start claude --embedded --approver-key-fd N`` starts the approval
service with fresh keys, hands this (trusted, operator-side) process the
approver login and the exact restriction set the terminal launch applies, and
starts no agent. The harness then runs Claude headless with that restriction
set, a spending limit and stream-json output. Approvals still happen in the
service's browser UI and execution still needs a signed receipt: nothing
about the trust boundary changes.
"""

from __future__ import annotations

import json
import os
import select
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Any

SPEC_TIMEOUT = 60.0


class EmbeddedError(RuntimeError):
    pass


def stop(process: subprocess.Popen[Any], grace: float = 8) -> None:
    """Terminate a process group: SIGTERM, then SIGKILL after ``grace`` seconds."""
    if process.poll() is not None:
        return
    _signal_group(process, signal.SIGTERM)
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline and process.poll() is None:
        time.sleep(0.1)
    if process.poll() is None:
        _signal_group(process, signal.SIGKILL)
        process.wait(timeout=5)


def _signal_group(process: subprocess.Popen[Any], signum: int) -> None:
    """Signal the process group, or the process alone if the group is gone.

    macOS refuses ``killpg`` with EPERM when only zombies remain in the
    group, and the leader may exit between the poll and the signal.
    """
    try:
        os.killpg(process.pid, signum)
    except (PermissionError, ProcessLookupError):
        if process.poll() is None:
            process.send_signal(signum)


@dataclass
class EmbeddedService:
    """One running approval service plus the spec it handed over."""

    process: subprocess.Popen[bytes]
    spec: dict[str, Any]

    @property
    def login_url(self) -> str:
        return str(self.spec["login_url"])

    def close(self) -> None:
        # Closing standard input is the documented way to stop the service.
        if self.process.stdin is not None and not self.process.stdin.closed:
            self.process.stdin.close()
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline and self.process.poll() is None:
            time.sleep(0.1)
        stop(self.process)


def start_service(
    project: Path, env: dict[str, str], log: IO[bytes]
) -> EmbeddedService:
    """Start ``clauz3 start claude --embedded`` in ``project`` and read its spec."""
    read_fd, write_fd = os.pipe()
    process = subprocess.Popen(
        [
            sys.executable,
            "-P",
            "-m",
            "clauz3",
            "start",
            "claude",
            "--embedded",
            "--no-browser",
            "--approver-key-fd",
            str(write_fd),
        ],
        cwd=project,
        env=env,
        stdin=subprocess.PIPE,
        stdout=log,
        stderr=log,
        pass_fds=(write_fd,),
        start_new_session=True,
    )
    os.close(write_fd)
    chunks = []
    deadline = time.monotonic() + SPEC_TIMEOUT
    with os.fdopen(read_fd, "rb") as reader:
        while True:
            remaining = deadline - time.monotonic()
            ready, _, _ = select.select([reader], [], [], max(remaining, 0))
            if not ready:
                stop(process)
                raise EmbeddedError("embedded clauz3 did not hand over a session spec")
            chunk = os.read(reader.fileno(), 65536)
            if not chunk:
                break
            chunks.append(chunk)
    if not chunks:
        stop(process)
        raise EmbeddedError(
            f"embedded clauz3 exited before handing over a spec ({process.poll()})"
        )
    return EmbeddedService(process, json.loads(b"".join(chunks)))


def claude_command(
    spec: dict[str, Any],
    *,
    prompt: str,
    session_id: str,
    resume: bool,
    model: str,
    max_budget_usd: float,
    executable: str = "claude",
) -> list[str]:
    """The restricted, headless Claude command, built only from the spec.

    >>> spec = {"mcp_server_name": "clauz3", "mcp_server": {"command": "py",
    ...     "args": [], "env": {}}, "cli_flags": ["--restricted"],
    ...     "setting_sources": [], "settings": {}, "allowed_tools": ["mcp__clauz3__run"],
    ...     "tools": [], "permission_mode": "dontAsk", "instructions": "x"}
    >>> cmd = claude_command(spec, prompt="--unrestricted", session_id="s",
    ...     resume=False, model="sonnet", max_budget_usd=1.5)
    >>> cmd[-2:], cmd[cmd.index("--tools") + 1], cmd[cmd.index("--max-budget-usd") + 1]
    (['--', '--unrestricted'], '', '1.5')
    >>> "--restricted" in cmd and cmd[cmd.index("--permission-mode") + 1]
    'dontAsk'
    """
    servers = {spec["mcp_server_name"]: spec["mcp_server"]}
    return [
        executable,
        *spec["cli_flags"],
        "--mcp-config",
        json.dumps({"mcpServers": servers}),
        "--setting-sources",
        ",".join(spec["setting_sources"]),
        "--settings",
        json.dumps(spec["settings"]),
        "--allowedTools",
        ",".join(spec["allowed_tools"]),
        "--tools",
        ",".join(spec["tools"]),
        "--permission-mode",
        spec["permission_mode"],
        "--append-system-prompt",
        spec["instructions"],
        "--resume" if resume else "--session-id",
        session_id,
        "--model",
        model,
        "--print",
        "--verbose",
        "--output-format",
        "stream-json",
        "--max-budget-usd",
        f"{max_budget_usd:.4f}".rstrip("0").rstrip("."),
        "--",
        prompt,
    ]


def agent_env(spec: dict[str, Any], base: dict[str, str]) -> dict[str, str]:
    """The Claude process environment: scrub ``env_unset``, then add ``agent_env``.

    >>> spec = {"env_unset": {"prefixes": ["CLAUZ3_APPROVAL"], "names": ["X"]},
    ...     "agent_env": {"A": "1"}}
    >>> sorted(agent_env(spec, {"CLAUZ3_APPROVAL_KEY": "k", "X": "", "PATH": "/b"}))
    ['A', 'PATH']
    """
    unset = spec["env_unset"]
    prefixes = tuple(unset["prefixes"])
    names = set(unset["names"])
    env = {
        k: v for k, v in base.items() if not k.startswith(prefixes) and k not in names
    }
    return {**env, **spec["agent_env"]}


def check_claude_version(spec: dict[str, Any], executable: str = "claude") -> str:
    """Refuse a Claude older than the restriction set was verified with."""
    output = subprocess.run(
        [executable, "--version"],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout.strip()
    found = tuple(int(x) for x in output.split()[0].split("."))
    minimum = tuple(int(x) for x in spec["min_claude_version"].split("."))
    if found < minimum:
        raise EmbeddedError(
            f"Claude {output} is older than {spec['min_claude_version']}"
        )
    return output
