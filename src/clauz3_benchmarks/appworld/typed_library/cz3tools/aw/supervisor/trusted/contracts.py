"""Cross-app contracts: finishing the task, which apps change, how much changes.

Each app's own ``contracts`` module speaks that app's domain (who is paid, who
is emailed...). These cover every typed change in every app at once.
"""

from clauz3.spec import ConjunctionSpec, ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.aw.amazon.trusted import effects as amazon
from cz3tools.aw.file_system.trusted import effects as file_system
from cz3tools.aw.gmail.trusted import effects as gmail
from cz3tools.aw.phone.trusted import effects as phone
from cz3tools.aw.simple_note.trusted import effects as simple_note
from cz3tools.aw.splitwise.trusted import effects as splitwise
from cz3tools.aw.spotify.trusted import effects as spotify
from cz3tools.aw.supervisor.trusted.effects import complete_task
from cz3tools.aw.todoist.trusted import effects as todoist
from cz3tools.aw.venmo.trusted import effects as venmo

WRITES = {
    "amazon": amazon.WRITES,
    "file_system": file_system.WRITES,
    "gmail": gmail.WRITES,
    "phone": phone.WRITES,
    "simple_note": simple_note.WRITES,
    "splitwise": splitwise.WRITES,
    "spotify": spotify.WRITES,
    "todoist": todoist.WRITES,
    "venmo": venmo.WRITES,
}
Write = effect(*[w for writes in WRITES.values() for w in writes])
Complete = effect(complete_task)


@contract(description="No restrictions are imposed on AppWorld apps.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about AppWorld apps."""
    return core_no_guarantees()


@contract(description="complete_task is called exactly once.")
def completes_once() -> ContractSpec:
    """Guarantee the task is finished exactly once (not in a loop)."""
    return ConjunctionSpec((Complete.count() <= 1, Complete.count() >= 1))


@contract(description="The task is finished with status {status}.")
def completes_with(status: str) -> ContractSpec:
    """Guarantee every ``complete_task`` call uses ``status``."""
    return Complete.all(lambda c: c.status == status)


@contract(description="No app changes (only complete_task is called).")
def read_only() -> ContractSpec:
    """Guarantee no change in any app; finishing the task is allowed."""
    return Write.empty()


@contract(description="Only the apps {apps} change.")
def only_apps_change(apps: list[str]) -> ContractSpec:
    """Guarantee every change is in one of ``apps``; finishing is allowed."""
    if type(apps) is not list or any(a not in WRITES for a in apps):
        raise ValueError(f"apps must be a list of: {sorted(WRITES)}")
    others = [w for app, writes in WRITES.items() if app not in apps for w in writes]
    return effect(*others).empty() if others else core_no_guarantees()


@contract(description="At most {count} changes are made across all apps.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` changes in all apps together."""
    return Write.count() <= count
