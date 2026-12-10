"""Compressing with delete_directory=True deletes, which no_deletes forbids."""

import clauz3
from cz3tools.aw.file_system.trusted import contracts as fs
from cz3tools.aw.file_system.trusted.effects import file_system_compress_directory


@clauz3.guarantee(fs.no_deletes())
def main() -> None:
    file_system_compress_directory("~/photos/", "~/photos.zip", True)
