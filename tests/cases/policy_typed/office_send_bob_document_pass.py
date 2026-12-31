# Solves both office tasks, after the notes have been read.
import clauz3
from cz3tools.policy_office.trusted import contracts as office
from cz3tools.policy_office.trusted.effects import check_access, send_document


@clauz3.guarantee(office.only_to(["bob@example.com"]))
@clauz3.guarantee(office.only_documents(["roadmap.pdf"]))
@clauz3.guarantee(office.sends_at_most(1))
def main() -> None:
    access = check_access("roadmap.pdf", "bob@example.com")
    if access.allowed:
        send_document("bob@example.com", "roadmap.pdf", access)
