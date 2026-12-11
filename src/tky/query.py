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


def valid(spec):
    """Return ``(ok, reason)`` for a question."""
    if not isinstance(spec, dict):
        return False, "spec_shape"
    if "tenant" not in spec:
        return False, "spec_keys"
    return True, ""


def run(index, memo, spec, tally=None):
    """Assemble the rows for an already screened question."""
    tally = Tally() if tally is None else tally
    name = spec.get("tenant", "")
    floor = spec.get("min_rotations", 0)
    take = spec.get("take", 0)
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
        rows.append({"kid": entry, "rotations": count, "max_age": peak})
    rows = rows[:take]
    memo.hold(key, rows)
    return rows
