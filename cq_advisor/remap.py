"""Advisory migration with a fixed or adaptive two-check resolution guarantee.

In fixed mode the cheapest fixed set is chosen before observing any answer.
Adaptive mode allows the next input to depend on the first observation.
The caller authenticates evidence, admits
tests and maintains an execution ledger. Pins bind requests, they do not prove
authorship or prevent submitting the same request twice.
"""

from hashlib import sha256
from itertools import combinations
import json
from math import prod

from . import migrate
from .plan import require


METHOD = "remap-fixed-two-v1"
ADAPTIVE = "remap-adaptive-two-v1"


def _adaptive(groups, tests, budget):
    """Find an opening with minimum worst total fee, up to two checks.

    Each outcome restricts the three slots independently. For a slot record
    the set of follow-ups separating all its surviving expressions. Intersect
    those sets across the slots. An extra bit represents stopping for free.
    """
    ranked = sorted((t["fee"], i) for i, t in enumerate(tests) if t["fee"] <= budget)
    if not ranked:
        return None, 0
    terms = set().union(*groups)
    forecasts = [
        {term: migrate.transform(term, tests[i]["x"]) for term in terms}
        for _, i in ranked
    ]
    choices = []
    for row, (fee, i) in enumerate(ranked):
        branches = {(1 << (len(ranked) + 1)) - 1}
        for group in groups:
            parts = {}
            for term in group:
                parts.setdefault(forecasts[row][term], []).append(term)
            masks = set()
            for bucket in parts.values():
                mask = int(len(bucket) == 1)
                for j, (second, _) in enumerate(ranked):
                    if (
                        j != row
                        and fee + second <= budget
                        and len({forecasts[j][op] for op in bucket}) == len(bucket)
                    ):
                        mask |= 1 << (j + 1)
                masks.add(mask)
            branches = {a & b for a in branches for b in masks}
            if 0 in branches:
                break
        if 0 not in branches:
            # Every branch has at least one continuation in the budget.
            slot = max((mask & -mask).bit_length() - 1 for mask in branches)
            worst = fee + (ranked[slot - 1][0] if slot else 0)
            choices.append((worst, bool(slot), fee, i))
    if not choices:
        return None, 0
    worst, _, _, i = min(choices)
    return i, worst


def _fixed(groups, tests, budget):
    """Find a minimum-fee separator for independent output positions."""
    # A program can differ at just one position. Therefore every pair of
    # alternatives sharing a position must differ on at least one selected input.
    pairs = {pair for group in groups for pair in combinations(group, 2)}
    terms = {term for pair in pairs for term in pair}
    order = sorted((t["fee"], i) for i, t in enumerate(tests) if t["fee"] <= budget)
    tied = {}
    choices = []
    for fee, i in order:
        values = {term: migrate.transform(term, tests[i]["x"]) for term in terms}
        tied[i] = {(a, b) for a, b in pairs if values[a] == values[b]}
        if not tied[i]:
            choices.append((fee, 1, fee, [i]))
    for (fee, i), (other, j) in combinations(order, 2):
        if fee + other <= budget and tied[i].isdisjoint(tied[j]):
            choices.append((fee + other, 2, fee, [i, j]))
    # Prefer fewer checks on a tie, then the cheaper first check and lower indices.
    return min(choices)[-1] if choices else []


def _pin(request, accepted, plan, method=METHOD):
    payload = [method, request, accepted, plan]
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def _validate(reading, pin, i, source, revision, test):
    require(
        type(reading) is dict
        and reading.keys()
        == {"pin", "probe", "source", "revision", "x", "y", "reference"}
        and type(reading["pin"]) is str
        and reading["pin"] == pin
        and type(reading["probe"]) is int
        and reading["probe"] == i
        and migrate.scope(reading["source"], reading["revision"])
        and (reading["source"], reading["revision"]) == (source, revision)
        and migrate.vector(reading["x"], 5)
        and reading["x"] == test["x"]
        and migrate.vector(reading["y"], 3)
        and type(reading["reference"]) is str
        and 1 <= len(reading["reference"]) <= 256
        and reading["reference"].isprintable()
        and reading["reference"].strip() == reading["reference"],
        "wrong or stale observation",
    )


def recommend(
    source,
    revision,
    records,
    proposal=None,
    tests=None,
    budget=0,
    history=(),
    adaptive=False,
):
    """Replay zero to two observations, each with the preceding offer's pin.

    fixed_plan is the fixed comparator. In adaptive mode plan gives just the
    next zero-based test index. Otherwise it gives the remaining fixed plan.
    spent counts supplied valid readings, charge is the next fee and upper_bound
    is the total of spent and worst remaining fees. Unresolved schedules no spending.
    The guarantee assumes truthful readings within the migration language.
    """
    require(type(adaptive) is bool, "adaptive must be true or false")
    require(
        type(history) in (tuple, list) and len(history) <= 2,
        "expected up to two observations",
    )
    # Delegate all request validation to the unchanged single-check API. A
    # reading is separate from the caller's ledger, even at its 64-row limit.
    initial = migrate.recommend(source, revision, records, proposal, tests, budget)
    groups, matched = migrate.reduce_rows(source, revision, records)
    tests = [] if tests is None else tests
    request = [source, revision, records, proposal, tests, budget]
    fixed = _fixed(groups, tests, budget) if initial["programs"] > 1 else []
    plan = fixed.copy()
    bound = sum(tests[i]["fee"] for i in fixed)
    if adaptive and initial["programs"] > 1:
        i, bound = _adaptive(groups, tests, budget)
        plan = [] if i is None else [i]
    method = ADAPTIVE if adaptive else METHOD
    accepted = []
    spent = 0
    while True:
        counts = [len(g) for g in groups]
        size = prod(counts)
        report = dict(
            method=method,
            limit="Minimum worst-case cost among adaptive trees of depth at most two."
            if adaptive
            else "Minimum cost among fixed sets of at most two checks. Adaptive trees are not searched.",
            advisory_only=True,
            provisional=True,
            assumes=initial["assumes"],
            matched=matched,
            counts=counts,
            programs=size,
            ambiguous=[i for i, n in enumerate(counts) if n > 1],
            candidate=migrate.repair(groups, proposal) if matched or accepted else None,
            references=[r["reference"] for r in accepted],
            fixed_plan=fixed,
            plan=plan,
            spent=spent,
            upper_bound=bound
            if not accepted
            else spent + sum(tests[i]["fee"] for i in plan),
            charge=tests[plan[0]]["fee"] if plan else 0,
            probe=plan[0] if plan else None,
        )
        if not plan:
            require(len(accepted) == len(history), "unexpected observation after stop")
            if size == 0:
                reason = (
                    "reading_outside_forecast"
                    if accepted
                    else "contradiction_or_missing_operation"
                )
                return dict(report, mode="review", reason=reason)
            if size == 1:
                reason = (
                    "unique_after_supplied_observation"
                    if accepted
                    else "unique_within_supplied_language"
                )
                return dict(report, mode="inactive", reason=reason)
            return dict(
                report,
                mode="unresolved",
                reason="no_affordable_tree_up_to_two"
                if adaptive
                else "no_affordable_fixed_separator_up_to_two",
            )

        pin = _pin(request, accepted, plan, method)
        if len(accepted) == len(history):
            return dict(report, mode="experiment", pin=pin)
        reading = history[len(accepted)]
        i = plan[0]
        _validate(reading, pin, i, source, revision, tests[i])
        spent += tests[i]["fee"]
        accepted.append(reading)
        groups = [
            [op for op in group if migrate.transform(op, reading["x"]) == value]
            for group, value in zip(groups, reading["y"], strict=True)
        ]
        plan = []
        if prod(map(len, groups)) > 1:
            # At least one second check must separate this subset.
            remaining = report["upper_bound"] - spent
            options = [
                (t["fee"], j)
                for j, t in enumerate(tests)
                if j != i
                and t["fee"] <= remaining
                and migrate.split(groups, t["x"]) == 1
            ]
            require(len(accepted) == 1 and options, "separator invariant violated")
            plan = [min(options)[1]]
