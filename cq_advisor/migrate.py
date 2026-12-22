"""Check a bounded three-column string migration. Never execute submitted code."""

from hashlib import sha256
from itertools import product
import json
from math import prod
import re
from .plan import require

FIELDS = "ABCDE"
OPS = "NULRFT"
ALPHABET = tuple(x + y for x, y in product(FIELDS, OPS))
EXAMPLE = ["aBp", "cDq", "eFr", "gHs", "iJt"]


def vector(v, n):
    return (
        type(v) is list
        and len(v) == n
        and all(type(w) is str and re.fullmatch("[a-zA-Z]{1,8}", w) for w in v)
    )


def valid(program):
    return type(program) is str and bool(re.fullmatch(r"(?:[A-E][NULRFT]){3}", program))


def transform(term, x):
    s = x[FIELDS.index(term[0])]
    return (s, s.upper(), s.lower(), s[::-1], s[0], s[-1])[OPS.index(term[1])]


def apply(program, x):
    require(valid(program) and vector(x, 5), "invalid transformation or input")
    return [transform(program[i : i + 2], x) for i in (0, 2, 4)]


def scope(source, revision):
    return (
        type(source) is str
        and re.fullmatch("[a-z]{1,32}", source)
        and type(revision) is int
        and 1 <= revision <= 1_000_000
    )


def reduce_rows(source, revision, records):
    require(
        scope(source, revision),
        "use canonical lowercase source letters and a positive revision",
    )
    require(
        type(records) is list and len(records) <= 64, "expected up to 64 scoped records"
    )
    groups = [list(ALPHABET) for _ in range(3)]
    included = []
    for i, r in enumerate(records):
        require(
            type(r) is dict
            and r.keys() == {"source", "revision", "x", "y"}
            and scope(r["source"], r["revision"])
            and vector(r["x"], 5)
            and vector(r["y"], 3),
            "malformed example",
        )
        if (r["source"], r["revision"]) != (source, revision):
            continue
        included.append(i)
        groups = [
            [op for op in options if transform(op, r["x"]) == v]
            for options, v in zip(groups, r["y"], strict=True)
        ]
    return groups, included


def repair(groups, proposal):
    if any(not g for g in groups):
        return None
    if all(len(g) == 1 for g in groups):
        return "".join(g[0] for g in groups)
    if not valid(proposal):
        return None
    parts = []
    for j, g in enumerate(groups):
        letter, op = proposal[2 * j : 2 * j + 2]
        parts.append(min(g, key=lambda s: (s[0] != letter, s[1] != op)))
    return "".join(parts)


def split(groups, x):
    sizes = []
    for group in groups:
        bins = {}
        for op in group:
            y = transform(op, x)
            bins[y] = bins.get(y, 0) + 1
        sizes.append(max(bins.values()))
    return prod(sizes)


def recommend(
    source, revision, records, proposal=None, tests=None, budget=0, reading=None
):
    """Offer one fully discriminating measurement only if feasible."""
    sets, used = reduce_rows(source, revision, records)
    if tests is None:
        tests = []
    require(
        type(tests) is list
        and len(tests) <= 24
        and type(budget) is int
        and 0 <= budget <= 1000000,
        "expected up to 24 admissible tests and total fee cap",
    )
    for test in tests:
        require(
            type(test) is dict
            and test.keys() == {"x", "fee"}
            and vector(test["x"], 5)
            and type(test["fee"]) is int
            and 1 <= test["fee"] <= 1000000,
            "invalid test",
        )
    counts = [len(opts) for opts in sets]
    size = prod(counts)
    report = dict(
        advisory_only=True,
        provisional=True,
        assumes="Complete scope, trustworthy examples and the stated program family. Verify these separately.",
        matched=used,
        counts=counts,
        programs=size,
        ambiguous=[i for i, n in enumerate(counts) if n > 1],
        candidate=None,
        spent=0,
        probe=None,
    )
    if proposal is not None:
        require(valid(proposal), "invalid six-letter proposal")
    if size == 0:
        require(reading is None, "no check available after a contradiction")
        return dict(report, mode="review", reason="contradiction_or_missing_operation")
    if used:
        report["candidate"] = repair(sets, proposal)
    if size == 1:
        require(reading is None, "no further check requested")
        return dict(report, mode="inactive", reason="unique_within_supplied_language")
    options = [(r["fee"], i) for i, r in enumerate(tests) if split(sets, r["x"]) == 1]
    if not options or min(options)[0] > budget:
        require(reading is None, "no affordable single check proposed")
        return dict(
            report,
            mode="unresolved",
            reason="no_affordable_single_separator",
            hypothetical_input=EXAMPLE.copy(),
            requires_input_validation=True,
        )
    charge, i = min(options)
    request = [source, revision, records, proposal, tests, budget, i]
    pin = sha256(
        json.dumps(request, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()
    if reading is None:
        return dict(report, mode="experiment", probe=i, charge=charge, pin=pin)
    require(
        type(reading) is dict
        and reading.keys()
        == {"pin", "probe", "source", "revision", "x", "y", "reference"}
        and reading["pin"] == pin
        and type(reading["probe"]) is int
        and reading["probe"] == i
        and scope(reading["source"], reading["revision"])
        and (source, revision) == (reading["source"], reading["revision"])
        and reading["x"] == tests[i]["x"]
        and vector(reading["y"], 3)
        and type(reading["reference"]) is str
        and reading["reference"].isprintable()
        and 1 <= len(reading["reference"]) <= 256
        and reading["reference"].strip() == reading["reference"],
        "wrong or stale observation",
    )
    new = {k: reading[k] for k in ("source", "revision", "x", "y")}
    next_sets = [
        [op for op in g if transform(op, new["x"]) == v]
        for g, v in zip(sets, new["y"], strict=True)
    ]
    fresh = [len(g) for g in next_sets]
    report.update(
        counts=fresh,
        programs=prod(fresh),
        ambiguous=[],
        candidate=repair(next_sets, None),
        reference=reading["reference"],
        spent=charge,
        probe=i,
    )
    if not all(fresh):
        return dict(report, mode="review", reason="reading_outside_forecast")
    return dict(report, mode="inactive", reason="unique_after_supplied_observation")
