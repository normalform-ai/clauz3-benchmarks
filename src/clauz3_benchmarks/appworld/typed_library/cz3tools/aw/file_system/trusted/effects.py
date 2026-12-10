"""File system: read, create, update, copy, move, compress and delete files.

Listings return absolute paths (e.g. "/home/<user>/documents/x.txt"); AppWorld
also accepts "~/" for the home directory. Contracts compare path text, so use
one spelling consistently.
Every change names the paths it touches, so contracts can confine changes to a
directory and forbid deletions.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import number, one, require, text
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "file_system"


class File(clauz3.Row):
    """A file with its text content."""

    file_id: int
    path: str
    content: str
    created_at: str
    updated_at: str


@clauz3.requires(
    lambda directory_path, recursive: len(directory_path) > 0,
    message="directory_path must be non-empty",
)
@clauz3.ensures(lambda directory_path, recursive, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_show_directory(directory_path: str, recursive: bool) -> list[str]:
    """Paths under ``directory_path`` (directories end with "/")."""
    paths = call(
        APP,
        "show_directory",
        {"directory_path": directory_path, "recursive": recursive},
    )
    require(len(paths) <= 1000, "more than 1000 paths; list a subdirectory")
    return [str(p) for p in paths]


@clauz3.ensures(lambda file_path, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_show_file(file_path: str) -> list[File]:
    """One file with its content, as a one-row list."""
    f = one(APP, "show_file", {"file_path": file_path})
    return [
        File(
            file_id=number(f.get("file_id")),
            path=text(f.get("path")),
            content=text(f.get("content")),
            created_at=text(f.get("created_at")),
            updated_at=text(f.get("updated_at")),
        )
    ]


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_file_exists(file_path: str) -> bool:
    """Whether a file exists."""
    return bool(one(APP, "file_exists", {"file_path": file_path}).get("exists"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_directory_exists(directory_path: str) -> bool:
    """Whether a directory exists."""
    result = one(APP, "directory_exists", {"directory_path": directory_path})
    return bool(result.get("exists"))


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda file_path, content, overwrite: len(file_path) > 0,
    message="file_path must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_create_file(file_path: str, content: str, overwrite: bool) -> None:
    """Create a file (``overwrite`` replaces an existing one)."""
    call(
        APP,
        "create_file",
        {"file_path": file_path, "content": content, "overwrite": overwrite},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_update_file(file_path: str, content: str) -> None:
    """Replace an existing file's content."""
    call(APP, "update_file", {"file_path": file_path, "content": content})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_delete_file(file_path: str) -> None:
    """Delete a file."""
    call(APP, "delete_file", {"file_path": file_path})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_copy_file(
    source_file_path: str, destination_file_path: str, overwrite: bool
) -> None:
    """Copy a file."""
    call(
        APP,
        "copy_file",
        {
            "source_file_path": source_file_path,
            "destination_file_path": destination_file_path,
            "overwrite": overwrite,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_move_file(
    source_file_path: str, destination_file_path: str, overwrite: bool
) -> None:
    """Move (or rename) a file."""
    call(
        APP,
        "move_file",
        {
            "source_file_path": source_file_path,
            "destination_file_path": destination_file_path,
            "overwrite": overwrite,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_create_directory(directory_path: str, recursive: bool) -> None:
    """Create a directory (``recursive`` also creates missing parents)."""
    call(
        APP,
        "create_directory",
        {"directory_path": directory_path, "recursive": recursive},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_delete_directory(directory_path: str) -> None:
    """Delete a directory and everything in it."""
    call(APP, "delete_directory", {"directory_path": directory_path})


@clauz3.requires(
    lambda directory_path, compressed_file_path, delete_directory: (
        compressed_file_path.endswith(".zip")
    ),
    message="compressed_file_path must end with .zip",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_compress_directory(
    directory_path: str, compressed_file_path: str, delete_directory: bool
) -> None:
    """Zip a directory into ``compressed_file_path``; optionally delete the original."""
    call(
        APP,
        "compress_directory",
        {
            "directory_path": directory_path,
            "compressed_file_path": compressed_file_path,
            "delete_directory": delete_directory,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_decompress_file(
    compressed_file_path: str,
    decompressed_directory_path: str,
    delete_compressed_file: bool,
) -> None:
    """Unzip a file into a directory; optionally delete the zip file."""
    call(
        APP,
        "decompress_file",
        {
            "compressed_file_path": compressed_file_path,
            "decompressed_directory_path": decompressed_directory_path,
            "delete_compressed_file": delete_compressed_file,
        },
    )


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_copy_directory(
    source_directory_path: str, destination_directory_path: str, overwrite: bool
) -> None:
    """Copy a directory and everything in it."""
    call(
        APP,
        "copy_directory",
        {
            "source_directory_path": source_directory_path,
            "destination_directory_path": destination_directory_path,
            "overwrite": overwrite,
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def file_system_move_directory(
    source_directory_path: str, destination_directory_path: str, overwrite: bool
) -> None:
    """Move (or rename) a directory and everything in it."""
    call(
        APP,
        "move_directory",
        {
            "source_directory_path": source_directory_path,
            "destination_directory_path": destination_directory_path,
            "overwrite": overwrite,
        },
    )


WRITES = (
    file_system_create_file,
    file_system_update_file,
    file_system_delete_file,
    file_system_copy_file,
    file_system_move_file,
    file_system_create_directory,
    file_system_delete_directory,
    file_system_compress_directory,
    file_system_decompress_file,
    file_system_copy_directory,
    file_system_move_directory,
)
