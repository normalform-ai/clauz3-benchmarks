"""Deleting completed tasks breaks no_deletes."""

import clauz3
from cz3tools.aw.todoist.trusted import contracts as todo
from cz3tools.aw.todoist.trusted.effects import todoist_delete_task, todoist_show_tasks


@clauz3.guarantee(todo.no_deletes())
def main() -> None:
    for t in todoist_show_tasks(2, ""):
        if t.is_completed:
            todoist_delete_task(t.task_id)
