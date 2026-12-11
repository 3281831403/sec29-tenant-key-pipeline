"""Public checks for sec29-tenant-key-pipeline.

The batch is generated deterministically, so a failure is reproducible.  These
checks pin what a batch reports about itself, what a row looks like, how the
floor trims a row list, and that a broken line never reaches the table.
"""

from __future__ import annotations

import json
import random
import re

from tky import STATES, pipeline

SEED = 71
CORPUS = 240
BAD = 12
QUERIES = 22
CAPACITY = 2

LARGE_CORPUS = 2400
LARGE_BAD = 120
LARGE_QUERIES = 220

ACCEPTED = CORPUS - BAD
LARGE_ACCEPTED = LARGE_CORPUS - LARGE_BAD

GROUPS = (
    "tenant-01",
    "tenant-02",
    "tenant-03",
    "tenant-04",
    "tenant-05",
    "tenant-06",
    "tenant-07",
    "tenant-08",
    "tenant-09",
    "tenant-10",
    "tenant-11",
    "tenant-12",
)
ITEMS = (
    "kid-2024-01",
    "kid-2024-02",
    "kid-2024-03",
    "kid-2024-04",
    "kid-2024-05",
    "kid-2024-06",
    "kid-2024-07",
    "kid-2024-08",
    "kid-2024-09",
)
FLOORS = (0, 1, 2, 4, 6)
TAKES = (1, 2, 3, 4, 6)
CAPACITIES = (0, 1, 2, 3)

EXPECTED_FIELDS = {
    "accepted",
    "rejected",
    "reject_reasons",
    "records",
    "tenants",
    "requests",
    "served",
    "store_hits",
    "store_misses",
    "busiest_tenants",
    "version",
}

_GROUP_RE = re.compile(r"^tenant-[0-9]{2}$")
_ITEM_RE = re.compile(r"^kid-[0-9]{4}-[0-9]{2}$")


def bad_lines():
    """12 broken lines, spread over the five refusal codes."""
    return [
        "tenant-01\tkid-2024-01\t1",
        "tenant-01\tkid-2024-01\t1\trotated\textra",
        "",
        "   ",
        "TENANT-01\tkid-2024-01\t1\trotated",
        "tenant-0\tkid-2024-01\t1\trotated",
        "tenant_01\tkid-2024-01\t1\trotated",
        "runner\tkid-2024-01\t1\trotated",
        "tenant-01\tid-2024-01\t1\trotated",
        "tenant-01\tKID-2024-01\t1\trotated",
        "tenant-01\tkid-2024-01!\t1\trotated",
        "tenant-01\t\t1\trotated",
    ]


def malformed_24():
    """Twenty four broken lines spread over the five refusal codes."""
    return [
        "tenant-02\tkid-2024-02\t1",
        "tenant-02\tkid-2024-02\t1\theld\textra",
        "",
        "  ",
        "TENANT-02\tkid-2024-02\t1\theld",
        "tenant-0\tkid-2024-02\t1\theld",
        "tenant_02\tkid-2024-02\t1\theld",
        "*\tkid-2024-02\t1\theld",
        "tenant-02\tid-2024-02\t1\theld",
        "tenant-02\tKID-2024-02\t1\theld",
        "tenant-02\tkid-2024-02!\t1\theld",
        "tenant-02\t\t1\theld",
        "tenant-02\tkid-2024-02\t\theld",
        "tenant-02\tkid-2024-02\t0\theld",
        "tenant-02\tkid-2024-02\t91\theld",
        "tenant-02\tkid-2024-02\tx\theld",
        "tenant-02\tkid-2024-02\t-3\theld",
        "tenant-02\tkid-2024-02\t 12\theld",
        "tenant-02\tkid-2024-02\t1\tHELD",
        "tenant-02\tkid-2024-02\t1\tstale",
        "tenant-02\tkid-2024-02\t1\t",
        "tenant-02\tkid-2024-02\t+12\theld",
        "ten\tkid-2024-02\t1\theld",
        "tenant-02\tkid-2024-02/x\t1\theld",
    ]

def make_lines(seed, n):
    """Deterministic batch: one line per tenant first, then a seeded spread."""
    rng = random.Random(seed)
    out = []
    for position in range(n):
        if position < len(GROUPS):
            name = GROUPS[position]
        else:
            name = rng.choice(GROUPS)
        entry = rng.choice(ITEMS)
        flag = "rotated" if rng.random() < 0.55 else "held"
        out.append("\t".join([
            name,
            entry,
            str(rng.randint(1, 90)),
            flag,
        ]))
    return out


def batch_with_rejects(seed, total, bad):
    good = make_lines(seed, total - bad)
    half = len(good) // 2
    broken = bad_lines()
    noisy = [broken[position % len(broken)] for position in range(bad)]
    return good[:half] + noisy + good[half:]


def parse_reference(lines):
    """Independent reading of a batch, used as ground truth."""
    records = []
    for line in lines:
        parts = line.strip().split("\t")
        if len(parts) != 4:
            continue
        name, entry, metric_text, flag = parts
        if not _GROUP_RE.match(name):
            continue
        if not _ITEM_RE.match(entry):
            continue
        if not metric_text.isdigit():
            continue
        metric = int(metric_text)
        if metric < 1 or metric > 90:
            continue
        if flag not in STATES:
            continue
        records.append(
            {
                "id": len(records),
                "tenant": name,
                "kid": entry,
                "age_days": metric,
                "state": flag,
            }
        )
    return records


def reference_rows(records, spec):
    """Independent answer to one question, from records only."""
    groups = {}
    for record in records:
        if record["tenant"] != spec["tenant"]:
            continue
        slot = groups.setdefault(record["kid"], {"count": 0, "peak": 0})
        if record["state"] != "rotated":
            continue
        slot["count"] += 1
        if record["age_days"] > slot["peak"]:
            slot["peak"] = record["age_days"]

    rows = [
        {"kid": entry, "rotations": slot["count"], "max_age": slot["peak"]}
        for entry, slot in groups.items()
        if slot["count"] >= spec["min_rotations"]
    ]
    rows.sort(key=lambda row: (-row["rotations"], row["kid"]))
    return rows[: spec["take"]]


def spec_at(name, floor, take):
    return {"tenant": name, "min_rotations": floor, "take": take}


def make_specs(seed, n, take=None):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        out.append(spec_at(rng.choice(GROUPS), rng.choice(FLOORS),
                           take if take is not None else rng.choice(TAKES)))
    return out


def f1(got, want):
    got_items = {row["kid"] for row in got}
    want_items = {row["kid"] for row in want}
    if not want_items:
        return 1.0 if not got_items else 0.0
    if not got_items:
        return 0.0
    common = len(got_items & want_items)
    if not common:
        return 0.0
    precision = common / len(got_items)
    recall = common / len(want_items)
    return 2 * precision * recall / (precision + recall)


BAD_SPECS = [
    "not a question",
    None,
    9,
    {},
    {"tenant": GROUPS[0], "min_rotations": 1},
    {"tenant": GROUPS[0], "min_rotations": 1, "take": 3, "kid": 1},
    {"tenant": "", "min_rotations": 1, "take": 3},
    {"kid": GROUPS[0], "min_rotations": 1, "take": 3},
    {"tenant": GROUPS[0].upper(), "min_rotations": 1, "take": 3},
    {"tenant": GROUPS[0], "min_rotations": -1, "take": 3},
    {"tenant": GROUPS[0], "min_rotations": 9, "take": 3},
    {"tenant": GROUPS[0], "min_rotations": 1, "take": 0},
    {"tenant": GROUPS[0], "min_rotations": 1, "take": 11},
    {"tenant": GROUPS[0], "min_rotations": True, "take": 3},
]


def test_batch_counts_taken_and_refused_lines():
    lines = make_lines(SEED + 21, 48) + bad_lines()
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 48
    assert report["rejected"] == BAD
    assert report["records"] == 48
    assert sum(report["reject_reasons"].values()) == BAD


def test_row_shape_and_ranking():
    lines = make_lines(SEED + 22, 240)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    spec = spec_at(GROUPS[0], 1, 5)
    answer = pipeline.ask(state, spec)
    assert answer["ok"] is True
    rows = answer["rows"]
    assert isinstance(rows, list)
    assert rows
    assert len(rows) <= 5
    for row in rows:
        assert set(row) == {"kid", "rotations", "max_age"}
        assert isinstance(row["rotations"], int) and not isinstance(row["rotations"], bool)
        assert isinstance(row["max_age"], int)
        assert row["rotations"] >= 1
    assert [(row["kid"], row["rotations"], row["max_age"]) for row in rows] == [
        (row["kid"], row["rotations"], row["max_age"]) for row in reference_rows(reference, spec)
    ]
    order = [(-row["rotations"], row["kid"]) for row in rows]
    assert order == sorted(order)


def test_floor_narrows_the_row_list():
    lines = make_lines(SEED + 23, 200)
    reference = parse_reference(lines)
    state = pipeline.open_batch(lines)
    for floor in FLOORS:
        spec = spec_at(GROUPS[1], floor, 10)
        got = pipeline.ask(state, spec)["rows"]
        assert got == reference_rows(reference, spec), floor
        assert all(row["rotations"] >= floor for row in got), floor


def test_refused_lines_stay_out_of_the_table():
    good = make_lines(SEED + 24, 32)
    lines = good[:16] + bad_lines() + good[16:]
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert report["accepted"] == 32
    assert report["rejected"] == BAD
    assert report["records"] == 32
    assert len(state["index"]["records"]) == 32


def test_summary_columns():
    lines = make_lines(SEED + 25, 64)
    state = pipeline.open_batch(lines)
    report = pipeline.summary(state)
    assert set(report) == EXPECTED_FIELDS
    assert report["version"] == "1"
    assert report["accepted"] == 64
    assert isinstance(report["busiest_tenants"], list)
    assert len(report["busiest_tenants"]) <= 3
    assert json.loads(pipeline.text(state)) == report
