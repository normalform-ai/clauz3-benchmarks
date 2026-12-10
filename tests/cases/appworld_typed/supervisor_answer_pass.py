"""Answer a question from Venmo data, changing nothing."""

import clauz3
from cz3tools.aw.supervisor.trusted import contracts as aw
from cz3tools.aw.supervisor.trusted.effects import complete_task, format_cents
from cz3tools.aw.venmo.trusted.effects import venmo_show_account


@clauz3.guarantee(aw.read_only())
@clauz3.guarantee(aw.completes_once())
@clauz3.guarantee(aw.completes_with("success"))
def main() -> None:
    account = venmo_show_account()[0]
    complete_task(format_cents(account.balance_cents), "success")
