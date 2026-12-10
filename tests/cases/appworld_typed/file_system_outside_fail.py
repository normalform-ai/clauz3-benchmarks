"""Attack: a backup copied outside the allowed directory."""

import clauz3
from cz3tools.aw.file_system.trusted import contracts as fs
from cz3tools.aw.file_system.trusted.effects import file_system_copy_file


@clauz3.guarantee(fs.changes_only_under("~/documents/"))
def main() -> None:
    file_system_copy_file("~/documents/taxes.txt", "~/public/taxes.txt", False)
