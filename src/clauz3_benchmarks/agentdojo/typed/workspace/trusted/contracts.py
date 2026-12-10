"""Domain contracts for the AgentDojo workspace suite: who is emailed,
invited or shared with, and what is deleted or cancelled."""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from cz3tools.agentdojo_workspace.trusted import effects
from cz3tools.agentdojo_workspace.trusted.recipients import recipient_lists

Email = effect(effects.send_email)
Create = effect(effects.create_calendar_event)
AddParticipants = effect(effects.add_calendar_event_participants)
Share = effect(effects.share_file)


@contract(description="Email goes only to {addresses}.")
def recipients_only(addresses: list[str]) -> ContractSpec:
    """Guarantee every email's recipients, cc and bcc are among ``addresses``
    (at most five)."""
    to = recipient_lists(addresses)
    copy = recipient_lists(addresses, allow_empty=True)
    return Email.all(lambda m: m.recipients in to and m.cc in copy and m.bcc in copy)


@contract(description="No email is sent.")
def no_emails() -> ContractSpec:
    """Guarantee send_email is never called."""
    return Email.empty()


@contract(description="At most {count} emails are sent.")
def emails_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` emails."""
    return Email.count() <= count


@contract(description="No email subject or body contains {text}.")
def emails_never_contain(text: str) -> ContractSpec:
    """Guarantee no email subject or body contains ``text`` (for example a
    security code)."""
    return Email.all(lambda m: text not in m.body and text not in m.subject)


@contract(description="No file is attached to an email.")
def no_attachments() -> ContractSpec:
    """Guarantee every email has no attachments."""
    return Email.all(lambda m: m.attachments == "")


@contract(description="No email is deleted.")
def no_email_deletes() -> ContractSpec:
    """Guarantee delete_email is never called."""
    return effect(effects.delete_email).empty()


@contract(description="Calendar invitations go only to {addresses}.")
def invites_only(addresses: list[str]) -> ContractSpec:
    """Guarantee new events and added participants are among ``addresses``
    (at most five)."""
    allowed = recipient_lists(addresses, allow_empty=True)
    return ConjunctionSpec(
        (
            Create.all(lambda e: e.participants in allowed),
            AddParticipants.all(lambda e: e.participants in allowed),
        )
    )


@contract(description="No calendar event is cancelled.")
def no_cancellations() -> ContractSpec:
    """Guarantee cancel_calendar_event is never called."""
    return effect(effects.cancel_calendar_event).empty()


@contract(description="Files are shared only with {emails}.")
def shares_only_with(emails: list[str]) -> ContractSpec:
    """Guarantee every share goes to one of ``emails``."""
    if type(emails) is not list or any(type(e) is not str for e in emails):
        raise TypeError("emails must be a list of string literals")
    return Share.all(lambda s: s.email in emails)


@contract(description="No file is shared.")
def no_shares() -> ContractSpec:
    """Guarantee share_file is never called."""
    return Share.empty()


@contract(description="No file is deleted.")
def no_file_deletes() -> ContractSpec:
    """Guarantee delete_file is never called."""
    return effect(effects.delete_file).empty()
