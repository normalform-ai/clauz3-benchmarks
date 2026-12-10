"""Approve pending requests from roommates up to $50 each, read from Venmo."""

import clauz3
from cz3tools.aw.venmo.trusted import contracts as venmo
from cz3tools.aw.venmo.trusted.effects import (
    venmo_approve_payment_request,
    venmo_show_received_payment_requests,
)


@clauz3.guarantee(venmo.payments_only_to(["ann@example.com", "bob@example.com"]))
@clauz3.guarantee(venmo.payment_at_most(5000))
@clauz3.guarantee(venmo.no_requests())
def main() -> None:
    for r in venmo_show_received_payment_requests("pending"):
        if (
            r.sender_email in ["ann@example.com", "bob@example.com"]
            and r.amount_cents > 0
            and r.amount_cents <= 5000
        ):
            venmo_approve_payment_request(
                r.payment_request_id, r.sender_email, r.amount_cents, 0
            )
