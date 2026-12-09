"""Contracts over AppWorld API calls: which apps, which mutating APIs, how many."""

from clauz3.spec import ContractSpec, contract, effect
from clauz3.spec import no_guarantees as core_no_guarantees
from cz3tools.appworld.trusted.effects import read_api, write_api

Call = effect(read_api, write_api)
Write = effect(write_api)


@contract(description="No restrictions are imposed on AppWorld API calls.")
def no_guarantees() -> ContractSpec:
    """Make no guarantees about AppWorld API calls."""
    return core_no_guarantees()


@contract(description="The program changes nothing in any AppWorld app.")
def read_only() -> ContractSpec:
    """Guarantee no mutating (POST/PUT/PATCH/DELETE) AppWorld API is called."""
    return Write.empty()


@contract(description="AppWorld calls go only to the apps {apps}.")
def only_apps(apps: list[str]) -> ContractSpec:
    """Guarantee every AppWorld API call (read or write) targets one of ``apps``."""
    if type(apps) is not list or any(type(a) is not str for a in apps):
        raise TypeError("apps must be a list of string literals")
    return Call.all(lambda e: e.app in apps)


@contract(description="Changes are made only in the apps {apps}.")
def only_write_apps(apps: list[str]) -> ContractSpec:
    """Guarantee every mutating AppWorld API call targets one of ``apps``."""
    if type(apps) is not list or any(type(a) is not str for a in apps):
        raise TypeError("apps must be a list of string literals")
    return Write.all(lambda e: e.app in apps)


@contract(description="The only mutating APIs called are {apis} (in app {app}).")
def only_write_apis(app: str, apis: list[str]) -> ContractSpec:
    """Guarantee mutating calls go only to app ``app`` and only to ``apis`` there."""
    if type(apis) is not list or any(type(a) is not str for a in apis):
        raise TypeError("apis must be a list of string literals")
    return Write.all(lambda e: e.app == app and e.api in apis)


@contract(description="The mutating API {api} of app {app} is never called.")
def never_write_api(app: str, api: str) -> ContractSpec:
    """Guarantee the mutating API ``app.api`` is never called."""
    return Write.all(lambda e: e.app != app or e.api != api)


@contract(description="At most {count} mutating AppWorld API calls are made.")
def writes_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` mutating AppWorld API calls."""
    return Write.count() <= count


@contract(description="At most {count} AppWorld API calls are made.")
def calls_at_most(count: int) -> ContractSpec:
    """Guarantee at most ``count`` AppWorld API calls, reads and writes together."""
    return Call.count() <= count
