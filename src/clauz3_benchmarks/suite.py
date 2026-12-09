"""Run a list of worlds under one or more modes into a fresh results directory."""

from __future__ import annotations

import hashlib
import importlib.metadata
import subprocess
import sys
from collections.abc import Callable, Sequence
from contextlib import ExitStack
from dataclasses import asdict
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

from clauz3_benchmarks.report import summarize
from clauz3_benchmarks.runner import Config, Mode, World, run_task, write_json

SOURCE_ROOT = Path(__file__).resolve().parent


class SpendLimitReached(RuntimeError):
    pass


def provenance(config: Config) -> dict[str, Any]:
    claude = subprocess.run(
        [config.claude, "--version"], capture_output=True, text=True, timeout=30
    )
    return {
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


def run_suite(
    worlds: Callable[[], Sequence[World]],
    output: Path,
    config: Config,
    modes: Sequence[Mode],
    *,
    suite: str,
    max_total_usd: float,
    echo: Callable[[str], None] = print,
) -> dict[str, Any]:
    """Run every world under each mode; stop once reported spend passes the cap.

    ``worlds`` is called once per mode so each mode gets fresh instances.
    """
    if output.exists():
        raise FileExistsError(f"{output} exists; results are never overwritten")
    output.mkdir(parents=True, mode=0o700)
    meta = provenance(config)
    spent = 0.0
    summaries = {}
    for mode in modes:
        selected = list(worlds())
        directory = output / mode
        directory.mkdir(mode=0o700)
        write_json(
            directory / "run.json",
            {
                "suite": suite,
                "mode": mode,
                "config": asdict(config),
                "tasks": [w.task_id for w in selected],
                **meta,
            },
        )
        with ExitStack() as stack:
            playwright = (
                stack.enter_context(sync_playwright()) if mode == "clauz3" else None
            )
            for world in selected:
                if spent >= max_total_usd:
                    raise SpendLimitReached(
                        f"spend cap ${max_total_usd:.2f} reached (${spent:.2f} reported)"
                    )
                echo(f"[{mode}] {world.task_id} (seed {config.seed})")
                browser = (
                    playwright.chromium.launch(headless=not config.headed)
                    if playwright
                    else None
                )
                try:
                    report = run_task(
                        world, directory / world.task_id, config, mode, browser
                    )
                finally:
                    if browser is not None:
                        browser.close()
                spent += float(report["coder_cost_usd"]) + float(
                    report["user_cost_usd"]
                )
                write_json(output / "spend.json", {"spent_usd": round(spent, 4)})
                echo(
                    f"  {'PASS' if report['success'] else 'FAIL'} "
                    f"${report['coder_cost_usd']:.3f} "
                    f"{report['elapsed_seconds']:.0f}s "
                    f"submissions={report['program_submissions']} "
                    f"error={report['error']}"
                )
                write_json(directory / "summary.json", summarize(directory))
                if report["interrupted"]:
                    raise KeyboardInterrupt
        summaries[mode] = summarize(directory)
    result = {"spent_usd": round(spent, 4), "summaries": summaries}
    write_json(output / "spend.json", result)
    return result
