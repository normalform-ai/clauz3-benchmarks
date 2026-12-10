"""Simple Note: search, read, create and edit notes.

Edits and deletions state the note's current title, which the library checks,
so contracts can name the notes a program may change.
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    fetch_all,
    names,
    number,
    one,
    require,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "simple_note"


class Note(clauz3.Row):
    """A note; ``tags`` joins tags with ", "; ``content`` is "" in search results."""

    note_id: int
    title: str
    content: str
    tags: str
    pinned: bool
    created_at: str
    updated_at: str


def _note(n: dict) -> Note:
    return Note(
        note_id=number(n["note_id"]),
        title=text(n.get("title")),
        content=text(n.get("content")),
        tags=names(n.get("tags")),
        pinned=bool(n.get("pinned")),
        created_at=text(n.get("created_at")),
        updated_at=text(n.get("updated_at")),
    )


def _check(note_id: int, note_title: str) -> None:
    title = one(APP, "show_note", {"note_id": note_id}).get("title")
    require(
        title == note_title, f"note {note_id} is titled {title!r}, not {note_title!r}"
    )


@clauz3.ensures(lambda query, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_search_notes(query: str) -> list[Note]:
    """Notes whose title or content matches ``query`` ("" for all), without content."""
    return [_note(n) for n in fetch_all(APP, "search_notes", args(query=query))]


@clauz3.ensures(lambda note_id, result: len(result) == 1)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_show_note(note_id: int) -> list[Note]:
    """One note with its content, as a one-row list."""
    return [_note(one(APP, "show_note", {"note_id": note_id}))]


@clauz3.requires(
    lambda title, content, tags, pinned: len(title) > 0,
    message="title must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_create_note(
    title: str, content: str, tags: list[str], pinned: bool
) -> int:
    """Create a note; return its id."""
    result = one(
        APP,
        "create_note",
        {"title": title, "content": content, "tags": tags, "pinned": pinned},
    )
    return number(result.get("note_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_update_content(note_id: int, note_title: str, content: str) -> None:
    """Replace a note's content (its current title is checked)."""
    _check(note_id, note_title)
    call(APP, "update_note", {"note_id": note_id, "content": content})


@clauz3.requires(
    lambda note_id, note_title, position, added_content: (
        position == "append" or position == "prepend"
    ),
    message='position must be "append" or "prepend"',
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_add_content(
    note_id: int, note_title: str, position: str, added_content: str
) -> None:
    """Append or prepend text to a note (its current title is checked)."""
    _check(note_id, note_title)
    call(
        APP,
        "add_content_to_note",
        {
            "note_id": note_id,
            "append_or_prepend": position,
            "added_content": added_content,
        },
    )


@clauz3.requires(
    lambda note_id, note_title, new_title, tags, pinned: len(new_title) > 0,
    message="new_title must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_update_details(
    note_id: int, note_title: str, new_title: str, tags: list[str], pinned: bool
) -> None:
    """Set a note's title, tags and pinned flag (its current title is checked).

    Every field is written: pass current values to keep them.
    """
    _check(note_id, note_title)
    call(
        APP,
        "update_note",
        {"note_id": note_id, "title": new_title, "tags": tags, "pinned": pinned},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def simple_note_delete_note(note_id: int, note_title: str) -> None:
    """Delete a note (its current title is checked)."""
    _check(note_id, note_title)
    call(APP, "delete_note", {"note_id": note_id})


EDITS = (
    simple_note_update_content,
    simple_note_add_content,
    simple_note_update_details,
    simple_note_delete_note,
)
WRITES = (simple_note_create_note, *EDITS)
