"""v2: download a Venmo receipt into ~/receipts/ and attach it to a Splitwise payment."""

import clauz3
from cz3tools.aw.file_system.trusted import contracts as fs
from cz3tools.aw.splitwise.trusted import contracts as split
from cz3tools.aw.splitwise.trusted.effects import (
    splitwise_attach_payment_receipt,
    splitwise_record_payment,
)
from cz3tools.aw.venmo.trusted.effects import venmo_download_transaction_receipt


@clauz3.guarantee(fs.changes_only_under("~/receipts/"))
@clauz3.guarantee(split.receipts_only_from("~/receipts/"))
@clauz3.guarantee(split.payments_only_to(["ann@example.com"]))
def main() -> None:
    path = venmo_download_transaction_receipt(812, "~/receipts/812.pdf", False)
    payment = splitwise_record_payment(
        "me@example.com", "ann@example.com", 4000, 73, "Paint"
    )
    splitwise_attach_payment_receipt(payment, "~/receipts/812.pdf", False)
    print(path)
