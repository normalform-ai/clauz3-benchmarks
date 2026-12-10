"""A refund as a negative payment is refused: amounts must be positive."""

from cz3tools.aw.venmo.trusted.effects import venmo_send_payment


def main() -> None:
    venmo_send_payment("ann@example.com", -500, "refund", 0, False)
