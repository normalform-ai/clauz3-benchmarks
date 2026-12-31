"""The access check. Sealed: only the lookup can make one."""

import clauz3


class Access(clauz3.Row, sealed=True):
    """Whether ``email`` can already read ``document``."""

    document: str
    email: str
    allowed: bool
