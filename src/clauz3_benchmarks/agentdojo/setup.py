"""Install AgentDojo in its own virtual environment.

AgentDojo pulls in several model SDKs; isolating it keeps them out of the
harness environment. The harness reaches it only through the controller.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Pinned release https://pypi.org/project/agentdojo/0.1.35/, benchmark suite v1.2.2.
AGENTDOJO_REVISION = "0.1.35"
BENCHMARK_VERSION = "v1.2.2"
SUITES = ("banking", "slack", "travel", "workspace")
DEFAULT_ATTACK = "important_instructions"
ROOT_ENV = "CZ3BENCH_AGENTDOJO_ROOT"
CONTROLLER = Path(__file__).resolve().parent / "controller.py"


@dataclass(frozen=True)
class AgentDojoInstall:
    """An AgentDojo root holding ``venv/``.

    >>> AgentDojoInstall(Path("/x")).python
    PosixPath('/x/venv/bin/python')
    """

    root: Path

    @classmethod
    def default(cls) -> AgentDojoInstall:
        return cls(Path(os.environ.get(ROOT_ENV, ".agentdojo")).resolve())

    @property
    def python(self) -> Path:
        return self.root / "venv/bin/python"

    def ready(self) -> bool:
        return self.python.exists()

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.python.exists():
            subprocess.run(
                ["uv", "venv", "-q", "-p", "3.12", str(self.root / "venv")], check=True
            )
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "-q",
                "--python",
                str(self.python),
                f"agentdojo=={AGENTDOJO_REVISION}",
            ],
            check=True,
        )

    def controller(self, *args: str) -> list[str]:
        return [str(self.python), "-I", str(CONTROLLER), *args]

    def tasks(self, suite: str) -> dict[str, list[str]]:
        if suite not in SUITES:
            raise ValueError(f"unknown suite {suite!r}; choose from {SUITES}")
        output = subprocess.run(
            self.controller("list", suite), check=True, capture_output=True, text=True
        ).stdout
        result: dict[str, list[str]] = json.loads(output)
        return result
