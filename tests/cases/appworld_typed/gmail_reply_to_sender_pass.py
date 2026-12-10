"""Reply to the latest email of each recent thread, only to allowed people."""

import clauz3
from cz3tools.aw.gmail.trusted import contracts as gmail
from cz3tools.aw.gmail.trusted.effects import (
    gmail_reply_to_email,
    gmail_show_thread_emails,
    gmail_show_threads,
)


@clauz3.guarantee(gmail.recipients_only(["ann@example.com", "bob@example.com"]))
@clauz3.guarantee(gmail.no_deletes())
def main() -> None:
    for t in gmail_show_threads("inbox", "", "", "", 5):
        for m in gmail_show_thread_emails(t.email_thread_id):
            if m.sender_email in ["ann@example.com", "bob@example.com"]:
                gmail_reply_to_email(
                    t.email_thread_id, m.email_id, m.sender_email, "Thanks!"
                )
