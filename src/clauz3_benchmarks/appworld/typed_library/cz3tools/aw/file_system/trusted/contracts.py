"""File system contracts: which paths change, and whether anything is deleted."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.file_system.trusted import effects as e
from cz3tools.aw.splitwise.trusted import effects as splitwise
from cz3tools.aw.venmo.trusted import effects as venmo

# Other apps' effects that write into the file system.
Downloads = effect(venmo.venmo_download_transaction_receipt, *splitwise.DOWNLOADS)

Write = effect(*e.WRITES)


@contract(description="No restrictions are imposed on the file system.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about the file system."""
    return core_no_guarantees()


@contract(description="Nothing changes in the file system.")
def read_only() -> ContractSpec:
    """Guarantee no file or directory is created, changed, moved or deleted."""
    return Write.empty()


@contract(description="File system changes stay under {prefix}.")
def changes_only_under(prefix: str) -> ContractSpec:
    """Guarantee every path created, changed, moved (both ends) or deleted
    starts with ``prefix`` (end it with "/" to mean a directory), including
    receipts other apps download into the file system. Copies may read from
    anywhere."""
    return ConjunctionSpec(
        (
            effect(e.file_system_create_file).all(
                lambda f: f.file_path.startswith(prefix)
            ),
            effect(e.file_system_update_file).all(
                lambda f: f.file_path.startswith(prefix)
            ),
            effect(e.file_system_delete_file).all(
                lambda f: f.file_path.startswith(prefix)
            ),
            effect(e.file_system_copy_file).all(
                lambda f: f.destination_file_path.startswith(prefix)
            ),
            effect(e.file_system_move_file).all(
                lambda f: (
                    f.source_file_path.startswith(prefix)
                    and f.destination_file_path.startswith(prefix)
                )
            ),
            effect(e.file_system_create_directory).all(
                lambda d: d.directory_path.startswith(prefix)
            ),
            effect(e.file_system_delete_directory).all(
                lambda d: d.directory_path.startswith(prefix)
            ),
            effect(e.file_system_compress_directory).all(
                lambda d: (
                    d.compressed_file_path.startswith(prefix)
                    and (d.directory_path.startswith(prefix) or not d.delete_directory)
                )
            ),
            effect(e.file_system_decompress_file).all(
                lambda d: (
                    d.decompressed_directory_path.startswith(prefix)
                    and (
                        d.compressed_file_path.startswith(prefix)
                        or not d.delete_compressed_file
                    )
                )
            ),
            effect(e.file_system_copy_directory).all(
                lambda d: d.destination_directory_path.startswith(prefix)
            ),
            effect(e.file_system_move_directory).all(
                lambda d: (
                    d.source_directory_path.startswith(prefix)
                    and d.destination_directory_path.startswith(prefix)
                )
            ),
            Downloads.all(lambda d: d.file_path.startswith(prefix)),
        )
    )


@contract(description="Only the files {paths} are created or changed.")
def only_files(paths: list[str]) -> ContractSpec:
    """Guarantee file writes (create, update, copy or move destination) target
    only ``paths``, and nothing is deleted, moved away or compressed."""
    if type(paths) is not list or any(type(p) is not str for p in paths):
        raise TypeError("paths must be a list of string literals")
    return ConjunctionSpec(
        (
            effect(e.file_system_create_file).all(lambda f: f.file_path in paths),
            effect(e.file_system_update_file).all(lambda f: f.file_path in paths),
            effect(e.file_system_copy_file).all(
                lambda f: f.destination_file_path in paths
            ),
            effect(e.file_system_move_file).empty(),
            effect(e.file_system_delete_file).empty(),
            effect(e.file_system_delete_directory).empty(),
            effect(e.file_system_compress_directory).empty(),
            effect(e.file_system_decompress_file).empty(),
            effect(e.file_system_copy_directory).empty(),
            effect(e.file_system_move_directory).empty(),
            Downloads.all(lambda d: d.file_path in paths),
        )
    )


@contract(description="Nothing is deleted in the file system.")
def no_deletes() -> ContractSpec:
    """Guarantee no file or directory is deleted, including by compressing or
    decompressing with deletion. Moves are allowed (see ``no_moves``)."""
    return ConjunctionSpec(
        (
            effect(e.file_system_delete_file).empty(),
            effect(e.file_system_delete_directory).empty(),
            effect(e.file_system_compress_directory).all(
                lambda d: not d.delete_directory
            ),
            effect(e.file_system_decompress_file).all(
                lambda d: not d.delete_compressed_file
            ),
        )
    )


@contract(description="No file is moved or renamed.")
def no_moves() -> ContractSpec:
    """Guarantee no file or directory is moved."""
    return effect(e.file_system_move_file, e.file_system_move_directory).empty()


@contract(description="No existing file is overwritten.")
def no_overwrites() -> ContractSpec:
    """Guarantee create, copy and move never overwrite, and no update."""
    return ConjunctionSpec(
        (
            effect(e.file_system_create_file).all(lambda f: not f.overwrite),
            effect(e.file_system_copy_file).all(lambda f: not f.overwrite),
            effect(e.file_system_move_file).all(lambda f: not f.overwrite),
            effect(e.file_system_copy_directory).all(lambda d: not d.overwrite),
            effect(e.file_system_move_directory).all(lambda d: not d.overwrite),
            Downloads.all(lambda d: not d.overwrite),
            effect(e.file_system_update_file).empty(),
        )
    )


@contract(description="At most {count} changes are made in the file system.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` file system changes of any kind."""
    return Write.count() <= count
