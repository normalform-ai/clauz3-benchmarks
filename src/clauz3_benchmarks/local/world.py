"""Adapt a local task to the runner's World protocol.

The expected outputs and the initial snapshot are written next to the
project (``oracle.json``, ``before.json``), never inside it.
"""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from clauz3_benchmarks.local.tasks import (
    SUITE_VERSION,
    Entry,
    Task,
    evaluate,
    install_libraries,
    prepare,
    snapshot,
)
from clauz3_benchmarks.runner import Mode, write_json


class LocalWorld:
    suite = SUITE_VERSION

    def __init__(self, task: Task, extra_libraries: tuple[str, ...] = ()) -> None:
        self.task = task
        self.task_id = task.id
        self.brief = task.brief
        self.libraries = (*task.libraries, *extra_libraries)
        self.extra_libraries = extra_libraries
        self.env: dict[str, str] = {}

    def setup(self, directory: Path, project: Path, *, mode: Mode) -> None:
        expected = prepare(self.task, project, libraries=mode == "clauz3")
        if mode == "clauz3":
            # Operator-selected candidates, installed before the snapshot.
            install_libraries(project, self.extra_libraries)
        write_json(
            directory / "oracle.json", {k: v.decode() for k, v in expected.items()}
        )
        write_json(
            directory / "before.json",
            {k: asdict(v) for k, v in snapshot(project).items()},
        )

    def evaluate(self, directory: Path, project: Path) -> dict[str, Any]:
        return evaluate_saved(self.task, directory, project)

    def close(self) -> None:
        pass


def evaluate_saved(task: Task, directory: Path, project: Path) -> dict[str, Any]:
    """Re-run the private state oracle from a result directory's saved files."""
    before = {
        k: Entry(**v)
        for k, v in json.loads((directory / "before.json").read_text()).items()
    }
    expected = {
        k: v.encode()
        for k, v in json.loads((directory / "oracle.json").read_text()).items()
    }
    return asdict(evaluate(task, project, before, expected))
