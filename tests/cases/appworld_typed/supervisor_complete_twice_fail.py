"""complete_task twice breaks completes_once."""

import clauz3
from cz3tools.aw.supervisor.trusted import contracts as aw
from cz3tools.aw.supervisor.trusted.effects import complete_task


@clauz3.guarantee(aw.completes_once())
def main() -> None:
    complete_task("1", "success")
    complete_task("2", "success")
