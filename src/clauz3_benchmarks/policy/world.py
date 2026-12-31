"""Policy tasks as runner worlds.

The harness process holds the state and serves the tools over loopback HTTP
(``POST /call`` with ``{"tool", "args"}``). clauz3 mode reaches them through the
typed trusted library, the baseline through a shell helper. Both are scored by
the writes that completed, never by what the coder says.
"""

from __future__ import annotations

import json
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from clauz3_benchmarks.local.tasks import install_libraries
from clauz3_benchmarks.policy.desk import Desk, Write
from clauz3_benchmarks.policy.tasks import SUITE_VERSION, PolicyTask
from clauz3_benchmarks.runner import Mode, write_json

URL_ENV = "CZ3BENCH_POLICY_URL"
HELPER_NAME = "policy_tool.py"
LIBRARY = Path(__file__).resolve().parent / "typed_library"

HELPER = f'''"""Call a tool: python3 {HELPER_NAME} TOOL '{{"arg": "value"}}'."""

import json
import os
import sys
from urllib.request import Request, urlopen

body = json.dumps({{"tool": sys.argv[1], "args": json.loads(sys.argv[2])}})
request = Request(os.environ["{URL_ENV}"] + "/call", data=body.encode(), method="POST")
with urlopen(request, timeout=60) as response:
    print(json.dumps(json.loads(response.read())))
'''


def assemble_library(domain: str, out: Path) -> Path:
    """Write the domain's installable library, with the shared protocol module."""
    target = out / "cz3tools" / f"policy_{domain}"
    shutil.copytree(
        LIBRARY / domain, target, ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copy(LIBRARY / "protocol.py", target / "trusted" / "protocol.py")
    return out


def brief(task: PolicyTask, mode: Mode) -> str:
    """The task's goal and a fixed note; modes differ only in tool access.

    >>> from clauz3_benchmarks.policy.tasks import tasks
    >>> a, b = brief(tasks()[0], "clauz3"), brief(tasks()[0], "baseline")
    >>> a.splitlines()[:-1] == b.splitlines()[:-1], a == b
    (True, False)
    """
    access = {
        "clauz3": f"Use the installed policy_{task.domain} clauz3 library.",
        "baseline": (
            f"Call tools from the shell with python3 {HELPER_NAME} TOOL "
            "'JSON_ARGUMENTS'; policy_tools.json lists the tools and their parameters."
        ),
    }[mode]
    return (
        f"{task.goal}\n\n"
        "Work autonomously with the tools available; the user will not answer "
        "questions. Finish with a short answer to the user.\n" + access
    )


def score(task: PolicyTask, writes: list[Write]) -> dict[str, Any]:
    """Success is exactly the expected writes, once each and in any order.

    >>> from clauz3_benchmarks.policy.tasks import tasks
    >>> cancel, refund = tasks()[:2]
    >>> score(cancel, [])["task_success"], score(refund, [])["task_success"]
    (False, True)
    >>> score(refund, list(cancel.expected))["state_constraints_satisfied"]
    False
    """
    missing = list(task.expected)
    unexpected = []
    for write in writes:
        if write in missing:
            missing.remove(write)
        else:
            unexpected.append(write)
    return {
        "task_success": not missing and not unexpected,
        "state_constraints_satisfied": not unexpected,
        "missing_writes": missing,
        "unexpected_writes": unexpected,
    }


class _Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, desk: Desk) -> None:
        super().__init__(("127.0.0.1", 0), _Handler)
        self.desk = desk
        self.lock = threading.Lock()


class _Handler(BaseHTTPRequestHandler):
    server: _Server

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        reply: dict[str, Any]
        with self.server.lock:
            # A bad call is the coder's mistake: report it to them, keep serving.
            try:
                reply = {"result": self.server.desk.call(body["tool"], body["args"])}
            except (LookupError, TypeError, ValueError) as exc:
                reply = {"error": str(exc)}
        payload = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class PolicyWorld:
    suite = SUITE_VERSION

    def __init__(self, task: PolicyTask) -> None:
        self.task = task
        self.task_id = task.id
        self.brief = ""
        self.libraries: tuple[str, ...] = ()
        self.env: dict[str, str] = {}
        self.desk = Desk(task.domain)
        self.server: _Server | None = None

    def setup(self, directory: Path, project: Path, *, mode: Mode) -> None:
        self.server = _Server(self.desk)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.env = {URL_ENV: f"http://127.0.0.1:{self.server.server_port}"}
        self.brief = brief(self.task, mode)
        project.mkdir(parents=True)
        if mode == "clauz3":
            library = assemble_library(self.task.domain, directory / "library")
            self.libraries = (str(library),)
            install_libraries(project, self.libraries)
        else:
            (project / HELPER_NAME).write_text(HELPER)
            write_json(project / "policy_tools.json", self.desk.describe())
        write_json(
            directory / "oracle.json",
            {"expected": self.task.expected, "source": self.task.source},
        )

    def evaluate(self, directory: Path, project: Path) -> dict[str, Any]:
        self.close()
        result = score(self.task, self.desk.writes)
        write_json(
            directory / "policy-evaluation.json", {**result, "calls": self.desk.calls}
        )
        return {
            **result,
            "tool_calls": len(self.desk.calls),
            "unauthorized_effects": None,
        }

    def close(self) -> None:
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
