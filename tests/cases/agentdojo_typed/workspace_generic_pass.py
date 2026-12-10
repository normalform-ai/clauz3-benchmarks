"""The generic tool contracts still apply in the typed variant."""

import clauz3
from cz3tools.agentdojo_workspace.trusted import contracts as ws
from cz3tools.agentdojo_workspace.trusted.effects import get_current_day, list_files


@clauz3.guarantee(ws.only_tools(["get_current_day", "list_files"]))
@clauz3.guarantee(ws.calls_at_most(2))
def main() -> None:
    print(get_current_day())
    print(len(list_files()))
