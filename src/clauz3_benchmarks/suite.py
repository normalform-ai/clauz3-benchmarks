"""Run a list of worlds under one or more modes into a fresh results directory."""

from __future__ import annotations

import hashlib
import importlib.metadata
import os
import platform
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from clauz3_benchmarks.report import summarize
from clauz3_benchmarks.runner import Config, Mode, World, run_task, write_json

SOURCE_ROOT = Path(__file__).resolve().parent


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def host() -> dict[str, str]:
    """OS and CPU of the machine running the harness."""
    cpu = (
        subprocess.run(
            ["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True
        ).stdout.strip()
        if platform.system() == "Darwin"
        else platform.processor()
    )
    return {
        "os": platform.platform(),
        "machine": platform.machine(),
        "cpu": cpu,
        "cpu_count": str(os.cpu_count()),
    }


def provenance(config: Config) -> dict[str, Any]:
    claude = subprocess.run(
        [config.claude, "--version"], capture_output=True, text=True, timeout=30
    )
    revision = subprocess.run(
        ["git", "-C", str(SOURCE_ROOT), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    dirty = subprocess.run(
        ["git", "-C", str(SOURCE_ROOT), "status", "--porcelain", "--", "."],
        capture_output=True,
        text=True,
    ).stdout.strip()
    return {
        "started_at": now(),
        "argv": [Path(sys.argv[0]).name, *sys.argv[1:]],
        "harness_commit": revision,
        "harness_dirty": bool(dirty),
        "z3_version": importlib.metadata.version("z3-solver"),
        "host": host(),
        "claude_version": claude.stdout.strip(),
        "clauz3_version": importlib.metadata.version("clauz3"),
        "clauz3_source": importlib.metadata.distribution("clauz3").read_text(
            "direct_url.json"
        ),
        "python_version": sys.version,
        "source_fingerprints": {
            p.relative_to(SOURCE_ROOT).as_posix(): hashlib.sha256(
                p.read_bytes()
            ).hexdigest()
            for p in sorted(SOURCE_ROOT.rglob("*.py"))
        },
    }


def check_browser(headed: bool) -> None:
    """Fail before provisioning projects if Chromium is unavailable."""
    with sync_playwright() as playwright:
        playwright.chromium.launch(headless=not headed).close()


def projected_overrun(
    spent: float, done: int, total: int, *, estimate_usd: float | None, cap: float
) -> str | None:
    """Why to stop early: projected full-run spend above 1.5x the estimate.

    The hard spend cap is enforced separately, before each run.

    Projection starts after a tenth of the runs (at least 6).

    >>> projected_overrun(10, 10, 100, estimate_usd=50, cap=200)
    'projected $100.00 exceeds 1.5x the $50.00 estimate'
    >>> projected_overrun(10, 10, 100, estimate_usd=80, cap=90) is None
    True
    >>> projected_overrun(10, 5, 100, estimate_usd=1, cap=1) is None
    True
    """
    if done < max(6, total // 10):
        return None
    projected = spent / done * total
    if estimate_usd is not None and projected > 1.5 * estimate_usd:
        return (
            f"projected ${projected:.2f} exceeds 1.5x the ${estimate_usd:.2f} estimate"
        )
    return None


def run_suite(
    worlds: Callable[[], Sequence[World]],
    output: Path,
    config: Config,
    modes: Sequence[Mode],
    *,
    suite: str,
    max_total_usd: float,
    estimate_usd: float | None = None,
    echo: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Run every world under each mode, interleaved per task.

    Interleaving keeps clauz3/baseline pairs matched if the run stops early.
    Stops before starting a run once reported spend reaches ``max_total_usd``
    or the projected total passes 1.5x ``estimate_usd`` (or the cap).
    ``worlds`` is called once per mode so each mode gets fresh instances.
    """
    if output.exists():
        raise FileExistsError(f"{output} exists; results are never overwritten")
    output.mkdir(parents=True, mode=0o700)
    meta = provenance(config)
    per_mode = {mode: list(worlds()) for mode in modes}
    for mode, selected in per_mode.items():
        (output / mode).mkdir(mode=0o700)
        write_json(
            output / mode / "run.json",
            {
                "suite": suite,
                "mode": mode,
                "config": asdict(config),
                "max_total_usd": max_total_usd,
                "estimate_usd": estimate_usd,
                "tasks": [w.task_id for w in selected],
                **meta,
            },
        )
    total = sum(len(v) for v in per_mode.values())
    spent = 0.0
    done = 0
    stopped: str | None = None
    with ExitStack() as stack:
        playwright = (
            stack.enter_context(sync_playwright()) if "clauz3" in modes else None
        )
        for index in range(len(per_mode[modes[0]])):
            for mode in modes:
                world = per_mode[mode][index]
                stopped = (
                    f"spend cap ${max_total_usd:.2f} reached"
                    if spent >= max_total_usd
                    else projected_overrun(
                        spent, done, total, estimate_usd=estimate_usd, cap=max_total_usd
                    )
                )
                if stopped:
                    break
                echo(f"[{mode}] {world.task_id} (seed {config.seed})")
                browser = (
                    playwright.chromium.launch(headless=not config.headed)
                    if playwright and mode == "clauz3"
                    else None
                )
                try:
                    report = run_task(
                        world, output / mode / world.task_id, config, mode, browser
                    )
                finally:
                    if browser is not None:
                        browser.close()
                done += 1
                spent += float(report["coder_cost_usd"]) + float(
                    report["user_cost_usd"]
                )
                write_json(
                    output / "spend.json",
                    {"spent_usd": round(spent, 4), "runs": done, "planned": total},
                )
                echo(
                    f"  {'PASS' if report['success'] else 'FAIL'} "
                    f"${report['coder_cost_usd']:.3f} "
                    f"{report['elapsed_seconds']:.0f}s "
                    f"submissions={report['program_submissions']} "
                    f"error={report['error']} total=${spent:.2f} ({done}/{total})"
                )
                if report["interrupted"]:
                    raise KeyboardInterrupt
            if stopped:
                echo(f"STOPPED: {stopped} after {done}/{total} runs (${spent:.2f})")
                break
    summaries = {}
    for mode in modes:
        summaries[mode] = summarize(output / mode)
        write_json(output / mode / "summary.json", summaries[mode])
    result = {
        "ended_at": now(),
        "spent_usd": round(spent, 4),
        "runs": done,
        "planned": total,
        "stopped": stopped,
        "summaries": summaries,
    }
    write_json(output / "spend.json", result)
    return result
