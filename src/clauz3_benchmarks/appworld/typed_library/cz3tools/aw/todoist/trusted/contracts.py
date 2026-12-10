"""Todoist contracts: who is assigned or invited, and whether anything is deleted."""

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.todoist.trusted import effects as e

Write = effect(*e.WRITES)
Delete = effect(*e.DELETES)


def _emails(values: list[str]) -> list[str]:
    if type(values) is not list or any(type(v) is not str for v in values):
        raise TypeError("emails must be a list of string literals")
    return values


@contract(description="No restrictions are imposed on Todoist.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about Todoist."""
    return core_no_guarantees()


@contract(description="Nothing changes in Todoist.")
def read_only() -> ContractSpec:
    """Guarantee no task, project, comment, assignment or invitation change."""
    return Write.empty()


@contract(description="Tasks are assigned only to {emails}.")
def assigns_only_to(emails: list[str]) -> ContractSpec:
    """Guarantee every assignment goes to one of ``emails`` ("" is unassigning)."""
    allowed = _emails(emails)
    return effect(e.todoist_assign_task).all(
        lambda a: a.assignee_email in allowed or a.assignee_email == ""
    )


@contract(description="Only {emails} are invited to projects.")
def invites_only(emails: list[str]) -> ContractSpec:
    """Guarantee every project invitation goes to one of ``emails``."""
    allowed = _emails(emails)
    return effect(e.todoist_invite_to_project).all(lambda i: i.email in allowed)


@contract(description="Tasks are created only in projects {project_ids}.")
def creates_only_in(project_ids: list[int]) -> ContractSpec:
    """Guarantee every new task or section is in one of ``project_ids``."""
    if type(project_ids) is not list or any(type(p) is not int for p in project_ids):
        raise TypeError("project_ids must be a list of integer literals")
    return effect(e.todoist_create_task, e.todoist_create_section).all(
        lambda t: t.project_id in project_ids
    )


@contract(description="Nothing is deleted or removed in Todoist.")
def no_deletes() -> ContractSpec:
    """Guarantee no task or project is deleted and no collaborator removed."""
    return Delete.empty()


@contract(description="At most {count} changes are made in Todoist.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` Todoist changes of any kind."""
    return Write.count() <= count
