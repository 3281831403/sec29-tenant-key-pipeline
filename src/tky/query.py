"""Question screening and row assembly.

A question names one tenant, a floor on rotated pairs and a cap on rows.
Screening is strict: exactly those three keys, a tenant shaped like the pool it
belongs to, a floor inside the documented span and a cap inside its own.  A
refused question moves nothing.

Only rotated pairs count.  The count column counts them per kid, the widest
column carries the max of their age_days, kid values below the floor are
dropped, and the rest come out by rotations, then by max_age, then by name.
"""

from __future__ import annotations

import re

from . import Tally

_GROUP = re.compile(r"^tenant-[0-9]{2}$")

_SPEC_KEYS = frozenset(("tenant", "min_rotations", "take"))
_FLOOR_MIN = 0
_FLOOR_MAX = 8
_TAKE_MIN = 1
_TAKE_MAX = 10


def valid(spec):
    """Return ``(ok, reason)`` for a question.

    Screening is strict: exactly the three documented keys, a tenant shaped like
    the pool, a floor inside its span and a cap inside its own.  Booleans are not
    integers here, even though Python says otherwise.
    """
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if set(spec) != _SPEC_KEYS:
        return False, "spec_keys"
    name = spec["tenant"]
    if not isinstance(name, str) or not _GROUP.match(name):
        return False, "spec_tenant"
    floor = spec["min_rotations"]
    if isinstance(floor, bool) or not isinstance(floor, int):
        return False, "spec_floor"
    if floor < _FLOOR_MIN or floor > _FLOOR_MAX:
        return False, "spec_floor"
    take = spec["take"]
    if isinstance(take, bool) or not isinstance(take, int):
        return False, "spec_take"
    if take < _TAKE_MIN or take > _TAKE_MAX:
        return False, "spec_take"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    name = spec["tenant"]
    floor = spec["min_rotations"]
    take = spec["take"]
    key = (name, floor, take)
    ready = memo.take(key)
    if ready is not None:
        return ready
    by_id = index["by_id"]
    rows = []
    for entry, ids in index["groups"].get(name, {}).items():
        tally.charge(1)
        count = 0
        peak = 0
        for rid in ids:
            tally.charge(1)
            record = by_id[rid]
            if record["state"] != "rotated":
                continue
            count += 1
            if record["age_days"] > peak:
                peak = record["age_days"]
        if count < floor:
            continue
        rows.append({"kid": entry, "rotations": count, "max_age": peak})
    rows.sort(key=lambda row: (-row["rotations"], row["kid"], row["max_age"]))
    rows = rows[:take]
    memo.hold(key, rows)
    return rows
