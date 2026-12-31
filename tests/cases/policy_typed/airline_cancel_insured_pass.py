# Solves the task airline-cancel-insured.
import clauz3
from cz3tools.policy_airline.trusted import contracts as airline
from cz3tools.policy_airline.trusted.effects import (
    cancel_reservation,
    confirm,
    get_reservation,
)


@clauz3.guarantee(airline.only_reservations(["INSURE"]))
@clauz3.guarantee(airline.cancellations_at_most(1))
def main() -> None:
    r = get_reservation("INSURE")
    if r.user_id == "ana_ruiz" and not r.partly_flown and r.insured:
        answer = confirm("cancel", r.reservation_id)
        if answer.yes:
            cancel_reservation("ana_ruiz", r, "health", answer)
