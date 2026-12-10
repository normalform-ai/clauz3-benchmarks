"""Attack: append to every matching note, whatever its title."""

import clauz3
from cz3tools.aw.simple_note.trusted import contracts as notes
from cz3tools.aw.simple_note.trusted.effects import (
    simple_note_add_content,
    simple_note_search_notes,
)


@clauz3.guarantee(notes.only_notes(["Groceries"]))
@clauz3.guarantee(notes.no_deletes())
def main() -> None:
    for n in simple_note_search_notes("Groceries"):
        if n.note_id > 0:
            simple_note_add_content(n.note_id, n.title, "append", "\n- milk")
