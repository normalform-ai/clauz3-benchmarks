"""Operator-side AppWorld controller, run with the isolated AppWorld venv's Python.

Imports only the standard library and ``appworld`` (never this package). It
points the API server at one task's initial databases, prints the task's
public information as one JSON line, waits for ``evaluate`` on standard input,
then saves the final state and prints AppWorld's own evaluation as one JSON
line. Ground truth never leaves this process except as pass/fail results.

Usage: python -I controller.py TASK_ID EXPERIMENT REMOTE_APIS_URL
"""

import json
import sys

from appworld import AppWorld


def main() -> None:
    task_id, experiment, apis_url = sys.argv[1:4]
    with AppWorld(
        task_id=task_id, experiment_name=experiment, remote_apis_url=apis_url
    ) as world:
        public = {
            "task_id": task_id,
            "instruction": world.task.instruction,
            "supervisor": world.task.supervisor,
            "app_descriptions": world.task.app_descriptions,
            "datetime": str(world.task.datetime),
        }
        print(json.dumps(public), flush=True)
        command = sys.stdin.readline().strip()
        if command != "evaluate":
            raise SystemExit(f"unexpected controller command {command!r}")
        # execute() saves the remote databases to the experiment output, which
        # is what AppWorld's state-based evaluator reads.
        world.execute("pass")
        tracker = world.evaluate()
        print(
            json.dumps(
                {
                    "success": tracker.success,
                    "pass_count": tracker.pass_count,
                    "num_tests": tracker.num_tests,
                    "tracker": tracker.to_dict(),
                },
                default=str,
            ),
            flush=True,
        )


if __name__ == "__main__":
    main()
