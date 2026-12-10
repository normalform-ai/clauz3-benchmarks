"""Assign the open tasks of a project to Ann; never delete."""

import clauz3
from cz3tools.aw.todoist.trusted import contracts as todo
from cz3tools.aw.todoist.trusted.effects import todoist_assign_task, todoist_show_tasks


@clauz3.guarantee(todo.assigns_only_to(["ann@example.com"]))
@clauz3.guarantee(todo.no_deletes())
@clauz3.guarantee(todo.invites_only([]))
def main() -> None:
    for t in todoist_show_tasks(2, ""):
        if not t.is_completed:
            todoist_assign_task(t.task_id, "ann@example.com")
