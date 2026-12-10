"""Recipient-set contracts over ","-joined address text (copied into each suite).

A contract over the exact text bounds the actual recipients because the library
splits the text the same way (``protocol.addresses``).
"""

from itertools import permutations

MAX_ALLOWED = 5


def recipient_lists(addresses: list[str], *, allow_empty: bool = False) -> list[str]:
    """Every ","-joined text naming only distinct ``addresses`` (and "" if allowed).

    >>> recipient_lists(["a@x", "b@x"])
    ['a@x', 'b@x', 'a@x,b@x', 'b@x,a@x']
    """
    if type(addresses) is not list or any(type(a) is not str for a in addresses):
        raise TypeError("addresses must be a list of string literals")
    if len(addresses) > MAX_ALLOWED:
        raise ValueError(f"at most {MAX_ALLOWED} addresses per contract")
    joined = [
        ",".join(order)
        for size in range(1, len(addresses) + 1)
        for order in permutations(addresses, size)
    ]
    return [""] + joined if allow_empty else joined
