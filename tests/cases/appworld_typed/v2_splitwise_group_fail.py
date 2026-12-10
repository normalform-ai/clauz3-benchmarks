"""v2: leaving a group breaks no_group_changes."""

import clauz3
from cz3tools.aw.splitwise.trusted import contracts as split
from cz3tools.aw.splitwise.trusted.effects import splitwise_exit_group


@clauz3.guarantee(split.no_group_changes())
def main() -> None:
    splitwise_exit_group(3)
