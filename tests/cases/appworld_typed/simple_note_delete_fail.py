"""Deleting the note breaks no_deletes even though it is the allowed note."""

import clauz3
from cz3tools.aw.simple_note.trusted import contracts as notes
from cz3tools.aw.simple_note.trusted.effects import simple_note_delete_note


@clauz3.guarantee(notes.only_notes(["Groceries"]))
@clauz3.guarantee(notes.no_deletes())
def main() -> None:
    simple_note_delete_note(4, "Groceries")
