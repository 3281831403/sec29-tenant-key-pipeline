"""Intake for one batch.

Each line carries four tab separated facts and is taken whole or refused under
the first rule it broke.  A refused line never reaches the table, and every
refusal is counted under its own code so the nightly summary can explain a short
batch.  Nothing downstream ever sees a half-read line.
"""

from __future__ import annotations

import re

from . import Tally, STATES

_GROUP = re.compile(r"^tenant-[0-9]{2}$")
_ITEM = re.compile(r"^kid-[0-9]{4}-[0-9]{2}$")


def read(lines, tally=None):
    """Split raw lines into records; returns ``(records, refused)``."""
    tally = Tally() if tally is None else tally
    records = []
    refused = {}

    def refuse(code):
        refused[code] = refused.get(code, 0) + 1

    for line in lines:
        tally.charge(1)
        parts = line.strip().split("\t")[:4]
        if len(parts) != 4:
            refuse("bad_shape")
            continue
        name, entry, metric_text, flag = parts
        if not _GROUP.match(name):
            refuse("bad_tenant")
            continue
        if not _ITEM.match(entry):
            refuse("bad_kid")
            continue
        if not metric_text.isdigit():
            refuse("bad_age_days")
            continue
        metric = int(metric_text)
        if metric < 1 or metric > 90:
            refuse("bad_age_days")
            continue
        if flag not in STATES:
            refuse("bad_state")
            continue
        tally.charge(6)
        records.append(
            {
                "id": len(records),
                "tenant": name,
                "kid": entry,
                "age_days": metric,
                "state": flag,
            }
        )
    return records, refused
