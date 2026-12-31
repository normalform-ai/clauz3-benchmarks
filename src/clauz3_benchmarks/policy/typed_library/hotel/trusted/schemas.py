"""Rows of the hotel desk. Sealed: only a lookup can make one."""

import clauz3


class Quote(clauz3.Row, sealed=True):
    """A possible stay. ``lead_days`` counts from today to check-in."""

    guest: str
    room_type: str
    start: str
    end: str
    rooms_free: int
    cost: int
    nights: int
    lead_days: int


class Member(clauz3.Row, sealed=True):
    """A guest's loyalty tier: none, silver, gold or platinum."""

    guest: str
    tier: str
