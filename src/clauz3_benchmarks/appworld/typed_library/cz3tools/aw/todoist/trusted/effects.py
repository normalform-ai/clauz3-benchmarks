"""Todoist: projects, sections, tasks, assignments, comments and invitations.

``section_id`` 0 means "no section". Dates are "YYYY-MM-DD".
"""

import clauz3
import deal
from cz3tools.aw.supervisor.trusted.common import (
    args,
    emails,
    fetch_all,
    fetch_some,
    names,
    number,
    one,
    require,
    text,
)
from cz3tools.aw.supervisor.trusted.protocol import call

APP = "todoist"
PRIORITIES = ("low", "medium", "high", "urgent")


class Project(clauz3.Row):
    """A project; ``sections`` joins "id:name" with ","; ``collaborator_emails``
    joins addresses with ","."""

    project_id: int
    name: str
    description: str
    is_favorite: bool
    is_archived: bool
    is_inbox: bool
    sections: str
    collaborator_emails: str
    num_tasks: int


class Task(clauz3.Row):
    """A task (``section_id`` 0 if none); ``labels`` joins label names with ", "."""

    task_id: int
    project_id: int
    section_id: int
    title: str
    description: str
    due_date: str
    priority: str
    is_completed: bool
    assignee_id: int
    labels: str


class User(clauz3.Row):
    """A Todoist user."""

    first_name: str
    last_name: str
    email: str


def _task(t: dict, project_id: int, section_id: int) -> Task:
    return Task(
        task_id=number(t["task_id"]),
        project_id=project_id,
        section_id=section_id,
        title=text(t.get("title")),
        description=text(t.get("description")),
        due_date=text(t.get("due_date")),
        priority=text(t.get("priority")),
        is_completed=bool(t.get("is_completed")),
        assignee_id=number(t.get("assignee_id")),
        labels=names(t.get("labels")),
    )


@clauz3.ensures(lambda result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_show_projects() -> list[Project]:
    """The user's projects (including archived ones)."""
    return [
        Project(
            project_id=number(p["project_id"]),
            name=text(p.get("name")),
            description=text(p.get("description")),
            is_favorite=bool(p.get("is_favorite")),
            is_archived=bool(p.get("is_archived")),
            is_inbox=bool(p.get("is_inbox")),
            sections=",".join(
                f"{s.get('id')}:{s.get('name')}"
                for s in p.get("sections") or []
                if s.get("id") is not None
            ),
            collaborator_emails=emails(p.get("collaborators")),
            num_tasks=number(p.get("num_tasks")),
        )
        for p in fetch_all(APP, "show_projects", {})
    ]


@clauz3.ensures(lambda project_id, assignee_email, result: len(result) <= 1000)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_show_tasks(project_id: int, assignee_email: str) -> list[Task]:
    """Every task of a project, across its sections; ``assignee_email`` keeps
    tasks assigned to that exact address ("" for all)."""
    listing = one(
        APP,
        "show_tasks",
        {"project_id": project_id, **args(assignee_email=assignee_email)},
    )
    tasks = [_task(t, project_id, 0) for t in listing.get("no_section_tasks") or []]
    for section in listing.get("sections") or []:
        tasks += [
            _task(t, project_id, number(section.get("section_id")))
            for t in section.get("tasks") or []
        ]
    require(len(tasks) <= 1000, "more than 1000 tasks")
    return tasks


@clauz3.requires(
    lambda query, max_results: max_results >= 1 and max_results <= 100,
    message="max_results must be between 1 and 100",
)
@clauz3.ensures(lambda query, max_results, result: len(result) <= max_results)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_search_users(query: str, max_results: int) -> list[User]:
    """Todoist users matching ``query``."""
    rows = fetch_some(APP, "search_users", args(query=query), max_results)
    return [
        User(
            first_name=text(u.get("first_name")),
            last_name=text(u.get("last_name")),
            email=text(u.get("email")),
        )
        for u in rows
    ]


# --- Changes -------------------------------------------------------------


@clauz3.requires(
    lambda project_id, title, section_id, description, due_date, priority: (
        len(title) > 0 and priority in ("low", "medium", "high", "urgent")
    ),
    message="title must be non-empty; priority low, medium, high or urgent",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_create_task(
    project_id: int,
    title: str,
    section_id: int,
    description: str,
    due_date: str,
    priority: str,
) -> int:
    """Create a task (``due_date`` "" for none); return its id."""
    result = one(
        APP,
        "create_task",
        {
            "project_id": project_id,
            "title": title,
            "description": description,
            "priority": priority,
            **args(section_id=section_id, due_date=due_date),
        },
    )
    return number(result.get("task_id"))


@clauz3.requires(
    lambda task_id, title, description, due_date, priority: (
        len(title) > 0 and priority in ("low", "medium", "high", "urgent")
    ),
    message="title must be non-empty; priority low, medium, high or urgent",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_update_task(
    task_id: int, title: str, description: str, due_date: str, priority: str
) -> None:
    """Set a task's title, description, due date and priority.

    Every field is written: pass current values to keep them.
    """
    call(
        APP,
        "update_task",
        {
            "task_id": task_id,
            "title": title,
            "description": description,
            "priority": priority,
            **args(due_date=due_date),
        },
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_set_task_completed(task_id: int, is_completed: bool) -> None:
    """Mark a task completed or not."""
    call(APP, "update_task", {"task_id": task_id, "is_completed": is_completed})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_assign_task(task_id: int, assignee_email: str) -> None:
    """Assign a task to a collaborator ("" unassigns it)."""
    call(
        APP,
        "assign_or_unassign_task",
        {"task_id": task_id, **args(assignee_email=assignee_email)},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_delete_task(task_id: int) -> None:
    """Delete a task."""
    call(APP, "delete_task", {"task_id": task_id})


@clauz3.requires(
    lambda task_id, content: len(content) > 0, message="content must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_post_comment(task_id: int, content: str) -> int:
    """Comment on a task; return the comment id."""
    result = one(APP, "post_task_comment", {"task_id": task_id, "content": content})
    return number(result.get("task_comment_id"))


@clauz3.requires(
    lambda name, description: len(name) > 0, message="name must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_create_project(name: str, description: str) -> int:
    """Create a project; return its id."""
    result = one(APP, "create_project", {"name": name, "description": description})
    return number(result.get("project_id"))


@clauz3.requires(
    lambda project_id, name: len(name) > 0, message="name must be non-empty"
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_create_section(project_id: int, name: str) -> int:
    """Create a section in a project; return its id."""
    result = one(APP, "create_section", {"project_id": project_id, "name": name})
    return number(result.get("section_id"))


@clauz3.requires(lambda project_id, email: "@" in email, message='needs "@"')
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_invite_to_project(project_id: int, email: str) -> None:
    """Invite someone to collaborate on a project."""
    call(APP, "send_project_invite", {"project_id": project_id, "email": email})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_remove_collaborator(project_id: int, email: str) -> None:
    """Remove a collaborator from a project."""
    call(
        APP,
        "remove_collaborator_from_project",
        {"project_id": project_id, "email": email},
    )


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_delete_project(project_id: int) -> None:
    """Delete a project and its tasks."""
    call(APP, "delete_project", {"project_id": project_id})


# --- v2 additions (coverage rule: docs + train/dev resources) -------------


@clauz3.requires(
    lambda project_id, name, description, is_favorite, is_archived: len(name) > 0,
    message="name must be non-empty",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_update_project(
    project_id: int, name: str, description: str, is_favorite: bool, is_archived: bool
) -> None:
    """Rewrite a project's name, description, favourite and archived flags
    (every field is written: pass current values to keep them)."""
    call(
        APP,
        "update_project",
        {
            "project_id": project_id,
            "name": name,
            "description": description,
            "is_favorite": is_favorite,
            "is_archived": is_archived,
        },
    )


@clauz3.requires(
    lambda task_id, title, description, due_date, priority: (
        len(title) > 0 and priority in ("low", "medium", "high", "urgent")
    ),
    message="title must be non-empty; priority low, medium, high or urgent",
)
@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_create_sub_task(
    task_id: int, title: str, description: str, due_date: str, priority: str
) -> int:
    """Add a sub-task to a task (``due_date`` "" for none); return its id."""
    result = one(
        APP,
        "create_sub_task",
        {
            "task_id": task_id,
            "title": title,
            "description": description,
            "priority": priority,
            **args(due_date=due_date),
        },
    )
    return number(result.get("sub_task_id"))


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_add_label(task_id: int, label_id: int) -> None:
    """Put an existing label on a task."""
    call(APP, "add_label_to_task", {"task_id": task_id, "label_id": label_id})


@deal.has("network", "io", "global", "import")
@clauz3.trusted
def todoist_remove_label(task_id: int, label_id: int) -> None:
    """Take a label off a task."""
    call(APP, "remove_label_from_task", {"task_id": task_id, "label_id": label_id})


DELETES = (todoist_delete_task, todoist_remove_collaborator, todoist_delete_project)
WRITES = (
    todoist_create_task,
    todoist_update_task,
    todoist_set_task_completed,
    todoist_assign_task,
    todoist_post_comment,
    todoist_create_project,
    todoist_create_section,
    todoist_invite_to_project,
    todoist_update_project,
    todoist_create_sub_task,
    todoist_add_label,
    todoist_remove_label,
    *DELETES,
)
