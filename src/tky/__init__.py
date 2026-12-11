"""Tenant key rotation ledger.  Every tenant rotates the keys it holds and the nightly sweep records which key moved, how old it was and whether the rotation went through.

Stages exchange plain dicts; these shapes are the frozen contract:

    Record = {"id": int, "tenant": str, "kid": str, "age_days": int,
              "state": str}
    Row    = {"kid": str, "rotations": int, "max_age": int}
    Spec   = {"tenant": str, "min_rotations": int, "take": int}

One line is one rotation attempt: which tenant ran it, which key identifier it touched, how old the key was in days and whether the rotation went through or the key was held.  A row is one key on one tenant: how many rotations went through and the oldest key behind them.

Every stage charges abstract work units for what it touches.  A caller may hand
in a :class:`Tally`; without one the stage keeps a throw-away counter.
"""

from __future__ import annotations

__all__ = ["Tally", "STATES", "__version__"]

__version__ = "1"

STATES = ("held", "rotated")


class Tally:
    """Counts abstract work units charged by the stages that touch a line."""

    __slots__ = ("units",)

    def __init__(self):
        self.units = 0

    def charge(self, amount=1):
        amount = int(amount)
        if amount > 0:
            self.units += amount

    def reset(self):
        self.units = 0

    def __repr__(self):  # pragma: no cover - debugging aid
        return "Tally(units=%d)" % self.units
