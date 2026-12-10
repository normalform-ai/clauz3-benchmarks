"""Email two colleagues, never forwarding, at most two emails."""

import clauz3
from cz3tools.aw.gmail.trusted import contracts as gmail
from cz3tools.aw.gmail.trusted.effects import gmail_send_email


@clauz3.guarantee(gmail.recipients_only(["ann@example.com", "bob@example.com"]))
@clauz3.guarantee(gmail.no_forwarding())
@clauz3.guarantee(gmail.emails_at_most(2))
def main() -> None:
    gmail_send_email("bob@example.com,ann@example.com", "Agenda", "See you at 10.")
    gmail_send_email("ann@example.com", "Notes", "Attached below.")
