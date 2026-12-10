"""complete_task requires status "success" or "fail"."""

from cz3tools.aw.supervisor.trusted.effects import complete_task


def main() -> None:
    complete_task("", "done")
