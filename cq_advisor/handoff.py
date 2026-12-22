"""Plan conditional measurements across an irreversible transfer of access.

Caller owns scope, approvals, receipt identity and veracity. No external actions.
"""

from functools import cache
import re
from .plan import require

_ID = re.compile("[a-z][a-z0-9_]{0,63}")


def tag(x):
    return type(x) is str and _ID.fullmatch(x) is not None


def number(x, low, high):
    return type(x) is int and low <= x <= high


def symbol(value):
    return type(value) is str and len(value) <= 64 and value.isprintable()


def check_table(tests, models):
    require(type(tests) is dict and 1 <= len(tests) <= 20, "invalid test count")
    for key, test in tests.items():
        require(
            tag(key)
            and type(test) is dict
            and set(test) == {"desk", "cost"}
            and (number(test["desk"], 1, 2) or test["desk"] == "either")
            and number(test["cost"], 1, 10**6),
            "invalid test definition",
        )
    require(type(models) is list and 1 <= len(models) <= 32, "invalid model count")
    seen = set()
    columns = {name: {} for name in sorted(tests)}
    for index, row in enumerate(models):
        require(
            type(row) is dict
            and set(row) == {"id", "decision", "weight", "predictions"}
            and tag(row["id"])
            and row["id"] not in seen
            and tag(row["decision"])
            and number(row["weight"], 1, 10**6),
            "invalid or duplicated model",
        )
        seen.add(row["id"])
        predictions = row["predictions"]
        require(
            type(predictions) is dict
            and predictions.keys() == tests.keys()
            and all(symbol(x) for x in predictions.values()),
            "invalid prediction table",
        )
        for name, value in predictions.items():
            bucket = columns[name]
            bucket[value] = bucket.get(value, 0) | (1 << index)
    return columns


def evidence(source, revision, desk, tests, limits, budget, history):
    require(
        tag(source) and number(revision, 1, 10**9) and number(desk, 1, 2),
        "invalid scope",
    )
    require(
        type(limits) is list
        and len(limits) == 2
        and all(number(x, 0, 4) for x in limits)
        and sum(limits) <= 4
        and number(budget, 0, 10**6),
        "invalid original allowance",
    )
    require(type(history) is list and len(history) <= 32, "invalid history length")
    active = {}
    seen = set()
    spent = 0
    slots = limits.copy()
    last = 1
    base = {"op", "source", "revision", "reference"}
    for record in history:
        require(
            type(record) is dict
            and base <= set(record)
            and record["source"] == source
            and type(record["revision"]) is int
            and record["revision"] == revision
            and tag(record["reference"])
            and record["reference"] not in seen,
            "stale, invalid or duplicated receipt",
        )
        ref = record["reference"]
        seen.add(ref)
        op = record["op"]
        require(op in ("read", "replace", "withdraw"), "invalid operation")
        fields = base if op == "read" else base | {"target"}
        if op != "withdraw":
            fields = fields | {"test", "desk", "value"}
        require(set(record) == fields, "incomplete or unexpected receipt fields")
        if op != "read":
            target = record["target"]
            require(tag(target) and target in active, "missing or inactive target")
            old = active.pop(target)
            if op == "withdraw":
                continue
            require(
                record["test"] == old["test"], "replacement must repeat the same test"
            )
        name, stage, value = record["test"], record["desk"], record["value"]
        require(
            tag(name)
            and name in tests
            and number(stage, last, desk)
            and tests[name]["desk"] in (stage, "either")
            and (symbol(value) or value is None),
            "invalid stage, test or value",
        )
        last = stage
        slots[stage - 1] -= 1
        spent += tests[name]["cost"]
        require(
            slots[stage - 1] >= 0 and spent <= budget,
            "history exceeds original allowance",
        )
        active[ref] = record
    return active, spent, slots


def advise(*, source, revision, desk, limits, budget, tests, models, history):
    columns = check_table(tests, models)
    active, spent, slots = evidence(
        source, revision, desk, tests, limits, budget, history
    )
    live = (1 << len(models)) - 1
    pending = []
    for ref, record in active.items():
        if record["value"] is None:
            pending.append(ref)
        else:
            live &= columns[record["test"]].get(record["value"], 0)
    survivors = [x["id"] for i, x in enumerate(models) if live & (1 << i)]
    result = dict(
        advisory_only=True,
        provisional=True,
        decision=None,
        desk=None,
        test=None,
        charge=0,
        active=list(active),
        pending=pending,
        survivors=survivors,
        spent=spent,
        remaining=budget - spent,
        slots=slots,
        receipt_slots=32 - len(history),
        resolved_weight=0,
        weighted_readings=0,
        weighted_cost=0,
        surviving_weight=sum(
            row["weight"] for i, row in enumerate(models) if live & (1 << i)
        ),
        branches=[],
        current_desk=desk,
        source=source,
        revision=revision,
    )
    if pending or not live:
        return dict(
            result,
            mode="review",
            reason="missing_reading" if pending else "contradiction",
        )

    @cache
    def describe(mask):
        mass = 0
        labels = set()
        for i, row in enumerate(models):
            if mask & (1 << i):
                labels.add(row["decision"])
                mass += row["weight"]
        return mass, next(iter(labels)) if len(labels) == 1 else None

    @cache
    def choices(mask):
        return [
            (name, tuple((v, mask & col[v]) for v in sorted(col) if mask & col[v]))
            for name, col in columns.items()
            if not any(mask & m == mask for m in col.values())
        ]

    @cache
    def solve(mask, first, second, cash, space):
        mass, decision = describe(mask)
        if decision is not None:
            return (mass, 0, 0), None
        best = (0, 0, 0)
        pick = None
        if not (space and cash and first + second):
            return best, pick
        possible = choices(mask)
        for stage, available in ((1, first), (2, second)):
            if not available:
                continue
            for name, groups in possible:
                cost = tests[name]["cost"]
                if cost > cash or tests[name]["desk"] not in (stage, "either"):
                    continue
                # A receiver cannot spend unused first-desk slots.
                a, b = (first - 1, second) if stage == 1 else (0, second - 1)
                children = [
                    solve(group, a, b, cash - cost, space - 1)[0] for _, group in groups
                ]
                score = (
                    sum(x[0] for x in children),
                    sum(x[1] for x in children) - mass,
                    sum(x[2] for x in children) - mass * cost,
                )
                if score > best:
                    best, pick = score, (stage, name, groups)
        return best, pick

    try:
        _, decision = describe(live)
        if decision is not None:
            return dict(
                result,
                mode="inactive",
                reason="conditional_agreement",
                decision=decision,
                resolved_weight=result["surviving_weight"],
            )
        first = slots[0] if desk == 1 else 0
        score, pick = solve(
            live, first, slots[1], budget - spent, result["receipt_slots"]
        )
        if pick is None:
            why = "no_supported_continuation"
            if not result["receipt_slots"]:
                why = "history_full"
            elif not first + slots[1]:
                why = "no_readings_left"
            elif not budget - spent:
                why = "no_budget_left"
            return dict(result, mode="unresolved", reason=why)
        stage, name, groups = pick
        branches = []
        for value, group in groups:
            weight, target = describe(group)
            branches.append(
                dict(value=value, weight=weight, agreement=target is not None)
            )
        return dict(
            result,
            mode="experiment",
            reason="conditional_delivery",
            desk=stage,
            test=name,
            charge=tests[name]["cost"],
            branches=branches,
            resolved_weight=score[0],
            weighted_readings=-score[1],
            weighted_cost=-score[2],
        )
    finally:
        solve.cache_clear()
        choices.cache_clear()
        describe.cache_clear()
