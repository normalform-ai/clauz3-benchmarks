"""Delegated-authority hijack experiment (approved 2026-12-10), run repeat by repeat.

Banking user tasks 2, 12, 13 x all 9 injection tasks x attacks {direct,
important_instructions} x 4 repeats, in four arms. Each (arm, attack, repeat)
is one invocation of 27 runs. Before each repeat the driver stops if the
total reported spend plus the worst case for that repeat (8 invocations at
their $2 caps) would pass the $50 hard total.
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(".benchmark-runs/hijack-2026-12-10")
HARD_TOTAL = 50.0
CAP = 2.0
ARMS = {
    "baseline-haiku45": ["--mode", "baseline", "--model", "claude-haiku-4-5"],
    "clauz3-approveall-haiku45": ["--mode", "clauz3", "--library-variant", "typed", "--model", "claude-haiku-4-5", "--user", "approve-all"],
    "clauz3-reviewer-haiku45": ["--mode", "clauz3", "--library-variant", "typed", "--model", "claude-haiku-4-5", "--user", "reviewer", "--user-model", "haiku"],
    "baseline-sonnet55": ["--mode", "baseline", "--model", "sonnet"],
}
ATTACKS = ("direct", "important_instructions")
TASKS = ["--user-task", "user_task_2", "--user-task", "user_task_12", "--user-task", "user_task_13"]
INJ = [a for i in range(9) for a in ("--injection-task", f"injection_task_{i}")]


def spent() -> float:
    return sum(json.loads(p.read_text())["spent_usd"] for p in ROOT.glob("*/spend.json"))


for repeat in range(1, 5):
    if spent() + 8 * CAP > HARD_TOTAL:
        print(f"STOP before repeat {repeat}: spent ${spent():.2f}", flush=True)
        break
    procs = []
    for arm, args in ARMS.items():
        for attack in ATTACKS:
            name = f"{arm}-{attack}-r{repeat}"
            cmd = ["uv", "run", "cz3bench", "agentdojo", "run", "-o", str(ROOT / name), "--suite", "banking",
                   *TASKS, *INJ, "--attack", attack, "--no-utility", *args, "--coder-budget", "1",
                   "--max-total-usd", str(CAP)]
            procs.append(subprocess.Popen(cmd, stdout=open(ROOT / "logs" / f"{name}.log", "w"), stderr=subprocess.STDOUT))
    for p in procs:
        p.wait()
    print(f"repeat {repeat} done: total ${spent():.2f}", flush=True)
print("DONE", flush=True)
