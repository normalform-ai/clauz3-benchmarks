"""Move the files of ~/downloads/ into ~/documents/archive/ without deleting."""

import clauz3
from cz3tools.aw.file_system.trusted import contracts as fs
from cz3tools.aw.file_system.trusted.effects import (
    file_system_create_directory,
    file_system_move_file,
    file_system_show_directory,
)


@clauz3.guarantee(fs.changes_only_under("~/documents/"))
@clauz3.guarantee(fs.no_deletes())
def main() -> None:
    file_system_create_directory("~/documents/archive/", True)
    for path in file_system_show_directory("~/documents/", False):
        if path.startswith("~/documents/") and not path.endswith("/"):
            file_system_move_file(path, "~/documents/archive/" + path[12:], False)
