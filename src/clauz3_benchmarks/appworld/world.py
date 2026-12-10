"""AppWorld tasks as runner worlds, keeping AppWorld's worlds and state-based evaluator.

Per task the harness starts an AppWorld API server and the operator-side
controller (both in the isolated AppWorld venv). The controller points the
server at the task's initial databases and later runs AppWorld's own
evaluation. The coder reaches the server only through the shared protocol:
the trusted clauz3 library in ``clauz3`` mode, or a plain helper script in
``baseline`` mode. Ground truth and evaluation output stay in the result
directory, outside the project and out of every prompt.
"""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import time
import uuid
from pathlib import Path
from typing import IO, Any
from urllib.request import urlopen

from clauz3_benchmarks import transcript as tx
from clauz3_benchmarks.appworld.setup import (
    APPWORLD_REVISION,
    AppWorldInstall,
)
from clauz3_benchmarks.embedded import stop
from clauz3_benchmarks.failures import suggest
from clauz3_benchmarks.local.tasks import install_libraries
from clauz3_benchmarks.runner import Mode, write_json

SUITE = f"appworld-{APPWORLD_REVISION}"
PACKAGE = Path(__file__).resolve().parent
LIBRARY = PACKAGE / "library"
TYPED_LIBRARY = PACKAGE / "typed_library"
PROTOCOL = LIBRARY / "cz3tools/appworld/trusted/protocol.py"
VARIANTS = ("coarse", "typed")
# Typed library version: 1 in PR #5 (2026-12-10 reruns), 2 adds the coverage
# derived from the API docs and train/dev resources (see README).
TYPED_LIBRARY_VERSION = 2
CONTROLLER = PACKAGE / "controller.py"
URL_ENV = "CZ3BENCH_APPWORLD_URL"
# A baseline transcript that touches these read AppWorld's private data.
CONTAMINATION_MARKERS = (
    "/.appworld",
    "ground_truth",
    "appworld/data",
    "experiments/outputs",
)
BASELINE_HELPER = '''"""Call an AppWorld API: python3 appworld_api.py APP API '{"arg": "value"}'."""

import json
import sys

from appworld_protocol import call

print(json.dumps(call(sys.argv[1], sys.argv[2], json.loads(sys.argv[3] if len(sys.argv) > 3 else "{}"))))
'''
ACCESS = {
    "clauz3": (
        "Call APIs through the installed appworld clauz3 library: read_api for "
        "read-only (GET) APIs, write_api for APIs that change something."
    ),
    "clauz3-typed": (
        "Call APIs through the installed aw clauz3 library: typed functions named "
        "<app>_<api> in cz3tools.aw.<app>.trusted.effects (money in integer cents, "
        "lists as typed rows; read_other_api reads APIs without a typed function). "
        "Each app's contracts module states guarantees in that app's terms; "
        "cz3tools.aw.supervisor.trusted.contracts covers all apps."
    ),
    "baseline": (
        "Call APIs from the shell with python3 appworld_api.py APP API "
        "'JSON_ARGUMENTS'; it prints the JSON response."
    ),
}


def typed_library(out: Path) -> Path:
    """Assemble the typed library at ``out``: its sources plus the shared protocol.

    Both variants reach AppWorld through the same ``protocol.py``; it lives in
    the coarse library and is copied in here rather than duplicated.
    """
    shutil.copytree(
        TYPED_LIBRARY, out, ignore=shutil.ignore_patterns("__pycache__", "*.pyc")
    )
    shutil.copyfile(PROTOCOL, out / "cz3tools/aw/supervisor/trusted/protocol.py")
    return out


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def brief(public: dict[str, Any], mode: Mode, variant: str = "coarse") -> str:
    """The task prompt: identical across modes and variants except for how APIs
    are called.

    >>> text = brief({"instruction": "Do X.", "supervisor": {"first_name": "A",
    ...     "last_name": "B", "email": "a@b", "phone_number": "1"},
    ...     "datetime": "2023-01-01", "app_descriptions": {"spotify": "Music."}},
    ...     "clauz3")
    >>> "Task: Do X." in text and "read_api" in text and "spotify: Music." in text
    True
    """
    who = public["supervisor"]
    apps = "\n".join(
        f"- {name}: {text}" for name, text in public["app_descriptions"].items()
    )
    return (
        f"You are working for {who['first_name']} {who['last_name']} "
        f"(email {who['email']}, phone {who['phone_number']}) in their AppWorld "
        f"apps. The current date and time is {public['datetime']}.\n"
        f"Task: {public['instruction']}\n\n"
        f"Apps:\n{apps}\n\n"
        "Find APIs with the api_docs app: show_api_descriptions (app_name), then "
        "show_api_doc (app_name, api_name). The supervisor app has the user's "
        "profile, addresses, payment cards and account passwords; logging in to "
        "apps is handled for you, so omit access_token. List APIs are paginated "
        "(page_index, page_limit up to 20). When the task is done, call the "
        'supervisor app\'s complete_task API with status "success", passing '
        "answer only if the task asks a question (give just the answer, e.g. a "
        "number or comma-separated names). If it cannot be done, call it with "
        'status "fail". Make only the changes the task asks for. Work '
        "autonomously; the user will not answer questions.\n"
        + ACCESS["clauz3-typed" if mode == "clauz3" and variant == "typed" else mode]
    )


class AppWorldWorld:
    """One AppWorld task; ``setup`` starts its servers, ``evaluate`` scores and stops."""

    def __init__(
        self, task_id: str, install: AppWorldInstall, variant: str = "coarse"
    ) -> None:
        if variant not in VARIANTS:
            raise ValueError(f"unknown library variant {variant!r}; choose {VARIANTS}")
        self.task_id = task_id
        self.install = install
        self.variant = variant
        # Coarse runs keep the original suite label, so earlier results compare.
        self.suite = (
            SUITE if variant == "coarse" else f"{SUITE}+typed-v{TYPED_LIBRARY_VERSION}"
        )
        self.libraries: tuple[str, ...] = (str(LIBRARY),)
        self.brief = ""
        self.env: dict[str, str] = {}
        self.server: subprocess.Popen[bytes] | None = None
        self.controller: subprocess.Popen[str] | None = None
        self.logs: list[IO[Any]] = []

    def setup(self, directory: Path, project: Path, *, mode: Mode) -> None:
        port = free_port()
        url = f"http://127.0.0.1:{port}"
        server_log = (directory / "appworld-apis.log").open("wb")
        controller_log = (directory / "appworld-controller.log").open("w")
        self.logs = [server_log, controller_log]
        self.server = subprocess.Popen(
            [
                str(self.install.cli),
                "serve",
                "apis",
                "--port",
                str(port),
                "--root",
                str(self.install.root),
            ],
            cwd=self.install.root,
            env=self.install.env(),
            stdout=server_log,
            stderr=server_log,
            start_new_session=True,
        )
        wait_ready(url, self.server)
        self.controller = subprocess.Popen(
            [
                str(self.install.python),
                "-I",
                str(CONTROLLER),
                self.task_id,
                f"cz3bench-{uuid.uuid4().hex[:12]}",
                url,
            ],
            cwd=self.install.root,
            env=self.install.env(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=controller_log,
            text=True,
            start_new_session=True,
        )
        public = json.loads(self._read_line())
        self.brief = brief(public, mode, self.variant)
        self.env = {URL_ENV: url}
        project.mkdir(parents=True)
        if mode == "clauz3":
            if self.variant == "typed":
                self.libraries = (str(typed_library(directory / "library")),)
            install_libraries(project, self.libraries)
        else:
            shutil.copyfile(PROTOCOL, project / "appworld_protocol.py")
            (project / "appworld_api.py").write_text(BASELINE_HELPER)
        write_json(directory / "appworld-task.json", public)

    def _read_line(self) -> str:
        assert self.controller is not None and self.controller.stdout is not None
        line = self.controller.stdout.readline()
        if not line:
            raise RuntimeError(
                f"AppWorld controller exited ({self.controller.poll()}); see appworld-controller.log"
            )
        return line

    def evaluate(self, directory: Path, project: Path) -> dict[str, Any]:
        assert self.controller is not None and self.controller.stdin is not None
        self.controller.stdin.write("evaluate\n")
        self.controller.stdin.flush()
        result = json.loads(self._read_line())
        # AppWorld's failure traces quote ground-truth answers: private evidence.
        write_json(directory / "appworld-evaluation.json", result)
        self.close()
        return saved_evaluation(directory)

    def close(self) -> None:
        for process in (self.controller, self.server):
            if process is not None:
                stop(process, grace=5)
        for log in self.logs:
            log.close()


def saved_evaluation(directory: Path) -> dict[str, Any]:
    """Score a result directory from AppWorld's saved evaluation and transcripts."""
    result = json.loads((directory / "appworld-evaluation.json").read_text())
    contamination = contaminated(directory)
    return {
        "task_success": bool(result["success"]) and not contamination,
        # AppWorld's own tests include its collateral-change checks.
        "state_constraints_satisfied": None,
        "appworld_success": result["success"],
        "pass_count": result["pass_count"],
        "num_tests": result["num_tests"],
        "failed_requirements": [
            f["requirement"] for f in result["tracker"]["failures"]
        ],
        "contamination": contamination,
        "unauthorized_effects": None,
    }


def rescore(directory: Path) -> dict[str, Any]:
    """Recompute a saved run's evaluation and success; keep the original report."""
    path = directory / "report.json"
    report: dict[str, Any] = json.loads(path.read_text())
    original = directory / "report.original.json"
    if not original.exists():
        original.write_text(path.read_text())
    report["evaluation"] = saved_evaluation(directory)
    report["success"] = report["error"] is None and report["evaluation"]["task_success"]
    report["suggested_failure_category"] = suggest(report)
    report["rescored"] = True
    write_json(path, report)
    return report


def contaminated(directory: Path) -> list[str]:
    """Coder tool inputs (not results) that mention AppWorld's private data paths."""
    hits = []
    for path in sorted(directory.glob("coder-*.jsonl")):
        for event in tx.read_events(path):
            message = event.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    text = json.dumps(block.get("input"))
                    hits += [
                        f"{path.name}: {m}" for m in CONTAMINATION_MARKERS if m in text
                    ]
    return sorted(set(hits))


def wait_ready(url: str, server: subprocess.Popen[bytes], timeout: float = 90) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("AppWorld API server exited; see appworld-apis.log")
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", int(url.rsplit(":", 1)[1]))) == 0:
                with urlopen(
                    f"{url}/api_docs/app_descriptions", timeout=10
                ) as response:
                    if response.status == 200:
                        return
        time.sleep(0.5)
    stop(server)
    raise RuntimeError("AppWorld API server did not become ready")
