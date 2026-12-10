"""Deleting old texts breaks no_deletes."""

import clauz3
from cz3tools.aw.phone.trusted import contracts as phone
from cz3tools.aw.phone.trusted.effects import (
    phone_delete_text_message,
    phone_search_text_messages,
)


@clauz3.guarantee(phone.no_deletes())
def main() -> None:
    for m in phone_search_text_messages("", "5550101"):
        phone_delete_text_message(m.message_id)
