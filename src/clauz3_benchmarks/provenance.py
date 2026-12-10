"""Provenance for a results root: harness versions, lineage, models, evidence manifest.

Everything recorded here is either read from the evidence or derived from it,
and each derived field says how. Fields that cannot be recovered are
``"unknown"``.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from clauz3_benchmarks import transcript as tx
from clauz3_benchmarks.results import MODES, suite_of
from clauz3_benchmarks.suite import host

PACKAGE = "src/clauz3_benchmarks"
# Never archived: the per-run approval store (approval history and session
# locks). No decision tokens or signing keys are written to evidence at all.
ARCHIVE_EXCLUDE = ("clauz3-home",)


def commit_fingerprints(repo: Path, commit: str) -> dict[str, str]:
    """sha256 of every harness ``.py`` file at ``commit``, keyed as in run.json."""
    names = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit, PACKAGE],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    result = {}
    for name in names:
        if name.endswith(".py"):
            data = subprocess.run(
                ["git", "-C", str(repo), "show", f"{commit}:{name}"],
                capture_output=True,
                check=True,
            ).stdout
            result[name.removeprefix(PACKAGE + "/")] = hashlib.sha256(data).hexdigest()
    return result


def match_commit(
    fingerprints: dict[str, str], candidates: dict[str, dict[str, str]]
) -> dict[str, Any]:
    """The commit whose harness files match ``fingerprints`` exactly, else the nearest.

    >>> match_commit({"a.py": "1"}, {"c1": {"a.py": "1"}, "c2": {"a.py": "2"}})
    {'commit': 'c1', 'exact': True, 'differing_files': []}
    >>> match_commit({"a.py": "3"}, {"c1": {"a.py": "1"}})["exact"]
    False
    """
    best: tuple[int, str, list[str]] | None = None
    for commit, files in candidates.items():
        differing = sorted(
            k
            for k in fingerprints.keys() | files.keys()
            if fingerprints.get(k) != files.get(k)
        )
        if best is None or len(differing) < best[0]:
            best = (len(differing), commit, differing)
    assert best is not None
    return {"commit": best[1], "exact": not best[2], "differing_files": best[2]}


def _mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, UTC).isoformat(
        timespec="seconds"
    )


def run_json(run: Path) -> Path:
    """The invocation's run.json: clauz3's if present, else the first mode's
    (single-mode invocations, such as baseline-only runs, have just one)."""
    found = [
        run / mode / "run.json" for mode in MODES if (run / mode / "run.json").exists()
    ]
    if not found:
        raise FileNotFoundError(f"no run.json under {run}")
    return found[0]


def invocation(
    run: Path, candidates: dict[str, dict[str, str]], lineage: dict[str, Any]
) -> dict[str, Any]:
    meta = json.loads(run_json(run).read_text())
    spend = json.loads((run / "spend.json").read_text())
    reports = sorted(run.glob("*/*/report.json"))
    models: dict[str, int] = {}
    for path in reports:
        report = json.loads(path.read_text())
        for model in (report.get("resolved_models") or {}).get("billed", []):
            models[model] = models.get(model, 0) + 1
    record: dict[str, Any] = {
        "invocation": run.name,
        "suite": suite_of(run.name),
        **lineage.get(run.name, {"lineage": "unknown"}),
        "tasks_planned": len(meta["tasks"]),
        "runs_done": spend.get("runs"),
        "runs_planned": spend.get("planned"),
        "spent_usd": spend["spent_usd"],
        "stopped": spend.get("stopped"),
        "model_alias": meta["config"]["model"],
        "resolved_models_billed": models,
        "claude_version": meta["claude_version"],
        "clauz3_version": meta["clauz3_version"],
        "clauz3_source": json.loads(meta["clauz3_source"]),
        "python_version": meta["python_version"].split()[0],
        "harness": match_commit(meta["source_fingerprints"], candidates),
    }
    for key in (
        "z3_version",
        "host",
        "started_at",
        "argv",
        "max_total_usd",
        "estimate_usd",
    ):
        if key in meta:
            record[key] = meta[key]
    if "started_at" not in meta:
        record["started_at"] = _mtime(run_json(run))
        record["started_at_source"] = "backfilled: mtime of run.json, written at start"
    last = max([run / "spend.json", *reports], key=lambda p: p.stat().st_mtime)
    record["ended_at"] = spend.get("ended_at") or _mtime(last)
    if "ended_at" not in spend:
        record["ended_at_source"] = "backfilled: newest mtime of spend.json or a report"
    return record


def backfill_models(root: Path) -> int:
    """Add ``resolved_models`` to reports that lack it, from their transcripts."""
    count = 0
    for path in sorted(root.glob("*/*/*/report.json")):
        report = json.loads(path.read_text())
        if "resolved_models" in report:
            continue
        events = [
            e
            for p in sorted(path.parent.glob("coder-*.jsonl"))
            for e in tx.read_events(p)
        ]
        report["resolved_models"] = tx.resolved_models(events)
        report["resolved_models_source"] = "backfilled from coder transcripts"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(report, indent=2, sort_keys=True, default=str) + "\n")
        tmp.replace(path)
        count += 1
    return count


def manifest(root: Path) -> dict[str, Any]:
    """sha256 and size of every evidence file, per invocation."""
    result: dict[str, Any] = {}
    for run in sorted(p for p in root.iterdir() if (p / "spend.json").exists()):
        files = {}
        for path in sorted(
            p for p in run.rglob("*") if p.is_file() and not p.is_symlink()
        ):
            data = path.read_bytes()
            files[path.relative_to(root).as_posix()] = {
                "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data),
                "archived": not any(part in ARCHIVE_EXCLUDE for part in path.parts),
            }
        result[run.name] = files
    return result


def archive(root: Path, out: Path, files: dict[str, Any]) -> None:
    """Compress the archivable evidence (and the manifest) into ``out``."""
    with tarfile.open(out, "w:gz") as tar:
        for entries in files.values():
            for name, info in entries.items():
                if info["archived"]:
                    tar.add(root / name, arcname=f"{root.name}/{name}")
        for extra in ("evidence-manifest.json", "provenance.json"):
            if (root / extra).exists():
                tar.add(root / extra, arcname=f"{root.name}/{extra}")


def build(
    root: Path, repo: Path, commits: list[str], lineage: dict[str, Any]
) -> dict[str, Any]:
    candidates = {c: commit_fingerprints(repo, c) for c in commits}
    runs = sorted(p for p in root.iterdir() if (p / "spend.json").exists())
    lock = (repo / "uv.lock").read_text()
    z3 = lock.split('name = "z3-solver"\nversion = "', 1)[1].split('"', 1)[0]
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "backfilled_for_all_invocations": {
            "z3_version": z3,
            "z3_version_source": "uv.lock of the harness environment (the runs used that env)",
            "host": host(),
            "host_source": "backfilled after the runs on the machine that ran them "
            "(not captured at run time; OS updates in between are not ruled out)",
        },
        "modes": list(MODES),
        "invocations": [invocation(r, candidates, lineage) for r in runs],
    }
