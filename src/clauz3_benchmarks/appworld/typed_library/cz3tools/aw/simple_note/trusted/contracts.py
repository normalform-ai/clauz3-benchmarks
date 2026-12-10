"""Simple Note contracts: which notes change, and whether any is deleted."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.simple_note.trusted import effects as e

Write = effect(*e.WRITES)
Edit = effect(*e.EDITS)
Create = effect(e.simple_note_create_note)


@contract(description="No restrictions are imposed on Simple Note.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Simple Note."""
    return core_no_guarantees()


@contract(description="Nothing changes in Simple Note.")
def read_only() -> ContractSpec:
    """Guarantee no note is created, edited or deleted."""
    return Write.empty()


@contract(description="Only the notes titled {titles} are created or changed.")
def only_notes(titles: list[str]) -> ContractSpec:
    """Guarantee every note created, edited or deleted is titled one of
    ``titles`` (edits name the current title, which the library checks)."""
    if type(titles) is not list or any(type(t) is not str for t in titles):
        raise TypeError("titles must be a list of string literals")
    return ConjunctionSpec(
        (
            Edit.all(lambda n: n.note_title in titles),
            Create.all(lambda n: n.title in titles),
        )
    )


@contract(description="No note is deleted.")
def no_deletes() -> ContractSpec:
    """Guarantee no note is deleted."""
    return effect(e.simple_note_delete_note).empty()


@contract(description="No note is created.")
def no_new_notes() -> ContractSpec:
    """Guarantee no note is created."""
    return Create.empty()


@contract(description="At most {count} changes are made in Simple Note.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Simple Note changes of any kind."""
    return Write.count() <= count
