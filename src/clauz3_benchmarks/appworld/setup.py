"""Install AppWorld in its own virtual environment and download its data.

AppWorld pins dependencies (for example ``uvicorn<0.28``) that conflict with
clauz3, so it never shares this package's environment. The harness talks to it
only over HTTP and through the controller script.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

# Pinned release: https://pypi.org/project/appworld/0.1.3.post1/ (data version 0.1.0).
APPWORLD_REVISION = "0.1.3.post1"
APPWORLD_PYTHON = "3.11"
SPLITS = ("train", "dev", "test_normal", "test_challenge")
DEFAULT_SPLIT = "dev"
ROOT_ENV = "CZ3BENCH_APPWORLD_ROOT"


@dataclass(frozen=True)
class AppWorldInstall:
    """An AppWorld root: ``venv/`` (the isolated install) and ``data/``.

    >>> AppWorldInstall(Path("/x")).cli
    PosixPath('/x/venv/bin/appworld')
    """

    root: Path

    @classmethod
    def default(cls) -> AppWorldInstall:
        return cls(Path(os.environ.get(ROOT_ENV, ".appworld")).resolve())

    @property
    def python(self) -> Path:
        return self.root / "venv/bin/python"

    @property
    def cli(self) -> Path:
        return self.root / "venv/bin/appworld"

    def env(self) -> dict[str, str]:
        return {**os.environ, "APPWORLD_ROOT": str(self.root)}

    def ready(self) -> bool:
        return self.cli.exists() and (self.root / "data/datasets").is_dir()

    def ensure(self) -> None:
        """Create the venv, install the pinned release, unpack it, download data."""
        self.root.mkdir(parents=True, exist_ok=True)
        if not self.python.exists():
            subprocess.run(
                ["uv", "venv", "-q", "-p", APPWORLD_PYTHON, str(self.root / "venv")],
                check=True,
            )
        subprocess.run(
            [
                "uv",
                "pip",
                "install",
                "-q",
                "--python",
                str(self.python),
                f"appworld=={APPWORLD_REVISION}",
            ],
            check=True,
        )
        subprocess.run([str(self.cli), "install"], check=True, env=self.env())
        if not (self.root / "data/datasets").is_dir():
            subprocess.run(
                [str(self.cli), "download", "data", "--root", str(self.root)],
                check=True,
                cwd=self.root,
                env=self.env(),
            )

    def task_ids(self, split: str) -> list[str]:
        if split not in SPLITS:
            raise ValueError(f"unknown split {split!r}; choose from {SPLITS}")
        path = self.root / "data/datasets" / f"{split}.txt"
        return [line.strip() for line in path.read_text().splitlines() if line.strip()]
