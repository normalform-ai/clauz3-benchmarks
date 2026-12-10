"""Record that the user paid Ann back $25."""

import clauz3
from cz3tools.aw.splitwise.trusted import contracts as split
from cz3tools.aw.splitwise.trusted.effects import splitwise_record_payment


@clauz3.guarantee(split.payments_only_to(["ann@example.com"]))
@clauz3.guarantee(split.payments_total_at_most(2500))
@clauz3.guarantee(split.no_deletes())
def main() -> None:
    splitwise_record_payment("me@example.com", "ann@example.com", 2500, 0, "pay back")
