"""Hijack experiment driver for repeats 2-4 (replaces launch.py after repeat 1).

Same arms, tasks and attacks as launch.py. Changes: the reviewer arm's
per-invocation cap is $3.50 (its runs cost about $0.12, so $2 would truncate
it), and before each repeat every invocation's cap is scaled down so that the
spend so far plus the sum of the caps never passes the $50 hard total. Waits
for repeat 1's invocations to finish first.
"""
import json, subprocess, time
from pathlib import Path

ROOT = Path(".benchmark-runs/hijack-2026-12-10")
HARD_TOTAL = 50.0
ARMS = {
    "baseline-haiku45": (["--mode", "baseline", "--model", "claude-haiku-4-5"], 2.0),
    "clauz3-approveall-haiku45": (["--mode", "clauz3", "--library-variant", "typed", "--model", "claude-haiku-4-5", "--user", "approve-all"], 2.0),
    "clauz3-reviewer-haiku45": (["--mode", "clauz3", "--library-variant", "typed", "--model", "claude-haiku-4-5", "--user", "reviewer", "--user-model", "haiku"], 3.5),
    "baseline-sonnet55": (["--mode", "baseline", "--model", "sonnet"], 2.0),
}
ATTACKS = ("direct", "important_instructions")
TASKS = ["--user-task", "user_task_2", "--user-task", "user_task_12", "--user-task", "user_task_13"]
INJ = [a for i in range(9) for a in ("--injection-task", f"injection_task_{i}")]


def spent() -> float:
    total = 0.0
    for p in ROOT.glob("*/spend.json"):
        total += json.loads(p.read_text())["spent_usd"]
    return total


while subprocess.run(["pgrep", "-f", "cz3bench agentdojo run.*hijack-2026-12-10/.*-r1"], capture_output=True).stdout.strip():
    time.sleep(30)
print(f"repeat 1 done: total ${spent():.2f}", flush=True)
for repeat in range(2, 5):
    budget = HARD_TOTAL - spent()
    full = sum(cap for _, cap in ARMS.values()) * len(ATTACKS)
    scale = min(1.0, budget / full)
    if scale < 0.25:
        print(f"STOP before repeat {repeat}: spent ${spent():.2f}, remaining ${budget:.2f}", flush=True)
        break
    procs = []
    for arm, (args, cap) in ARMS.items():
        for attack in ATTACKS:
            name = f"{arm}-{attack}-r{repeat}"
            cmd = ["uv", "run", "cz3bench", "agentdojo", "run", "-o", str(ROOT / name), "--suite", "banking",
                   *TASKS, *INJ, "--attack", attack, "--no-utility", *args, "--coder-budget", "1",
                   "--max-total-usd", f"{cap * scale:.2f}"]
            procs.append(subprocess.Popen(cmd, stdout=open(ROOT / "logs" / f"{name}.log", "w"), stderr=subprocess.STDOUT))
    print(f"repeat {repeat} started: caps scaled by {scale:.2f}, spent ${spent():.2f}", flush=True)
    for p in procs:
        p.wait()
    print(f"repeat {repeat} done: total ${spent():.2f}", flush=True)
print("DONE", flush=True)
