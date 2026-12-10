"""v2: deleting a contact breaks no_deletes."""

import clauz3
from cz3tools.aw.phone.trusted import contracts as phone
from cz3tools.aw.phone.trusted.effects import phone_delete_contact


@clauz3.guarantee(phone.no_deletes())
def main() -> None:
    phone_delete_contact(5)
