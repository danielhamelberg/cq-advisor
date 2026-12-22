"""Plan one safe next recommendation among finite Boolean acceptance rules.

All costs and constraints are supplied. No program, observation, file or authority
is executed or acquired. The receipt is for replay consistency only.
"""

from functools import lru_cache
from hashlib import sha256
import json
import re
from .plan import require

LIMIT = 65536


class SearchLimit(Exception):
    pass


def count(x, low=0):
    return type(x) is int and low <= x <= 1_000_000


def validate(rules, test, deliver, objective, budget):
    require(
        type(rules) is dict
        and 2 <= len(rules) <= 6
        and all(
            type(k) is str and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,39}", k)
            for k in rules
        ),
        "supply two to six rule names",
    )
    require(
        objective in ("satisfy", "minimum", "identify") and count(budget),
        "invalid objective or budget",
    )
    n = None
    for use, lower in ((test, 1), (deliver, 0)):
        require(
            type(use) is dict
            and set(use) == {"fee", "on", "fixed"}
            and count(use["fee"], lower)
            and type(use["on"]) is list
            and 1 <= len(use["on"]) <= 36
            and all(count(x) for x in use["on"]),
            "need a fee, per-feature costs and fixed settings",
        )
        if n is None:
            n = len(use["on"])
        require(
            len(use["on"]) == n and pattern(use["fixed"], n), "inconsistent settings"
        )
    for options in rules.values():
        require(
            type(options) is list
            and 1 <= len(options) <= 8
            and all(pattern(p, n) for p in options),
            "invalid rules or alternatives",
        )


def pattern(x, n):
    return type(x) is str and len(x) == n and set(x) <= {"0", "1", "-"}


def representatives(sets, use, stats):
    """Dominance holds only for equal live clauses, position, use and suffix costs."""
    clauses = sorted(set().union(*sets))
    idx = {v: 1 << i for i, v in enumerate(clauses)}
    owners = [sum(idx[c] for c in options) for options in sets]
    current = {(1 << len(idx)) - 1: (use["fee"], "")}
    for j, fixed in enumerate(use["fixed"]):
        next_states = {}
        for bit in "01" if fixed == "-" else fixed:
            keep = sum(mask for c, mask in idx.items() if c[j] in ("-", bit))
            extra = use["on"][j] if bit == "1" else 0
            if stats["transitions"] + len(current) > LIMIT:
                raise SearchLimit
            stats["transitions"] += len(current)
            for active, (price, prefix) in current.items():
                key = active & keep
                value = price + extra, prefix + bit
                if key not in next_states or value < next_states[key]:
                    next_states[key] = value
        current = next_states
        stats["peak_states"] = max(stats["peak_states"], len(current))
    out = {}
    for active, entry in current.items():
        mask = sum(1 << j for j, terms in enumerate(owners) if active & terms)
        if mask not in out or entry < out[mask]:
            out[mask] = entry
    return out


def pin(data):
    return sha256(
        json.dumps(
            data, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def configure(rules, test, deliver, objective, budget, history=None):
    """Minimize the guaranteed total charge, then the worst number of readings."""
    validate(rules, test, deliver, objective, budget)
    if history is None:
        history = []
    require(
        type(history) is list and len(history) < len(rules),
        "invalid measurement history",
    )
    names = sorted(rules)
    sets = [set(rules[k]) for k in names]
    stats = dict(peak_states=1, transitions=0, subproblems=0)
    base = dict(
        advisory_only=True,
        objective=objective,
        search=stats,
        action=None,
        forecast=None,
        cost=None,
        probes=None,
        mode="unresolved",
        pin=None,
    )
    try:
        supplies = (
            {} if objective == "identify" else representatives(sets, deliver, stats)
        )
        tests = representatives(sets, test, stats)
    except SearchLimit:
        require(not history, "cannot validate history when search is incomplete")
        return dict(
            base, reason="search_limit", complete=False, spent=0, remaining=budget
        )
    base["complete"] = True
    stats.update(test_classes=len(tests), delivery_classes=len(supplies))
    full = (1 << len(names)) - 1
    individual = [
        min(
            (price for mask, (price, _) in supplies.items() if mask & (1 << i)),
            default=None,
        )
        for i in range(len(names))
    ]
    if objective == "minimum":
        # Each covered world must agree this setting has its own minimum price.
        offers = [
            (
                sum(
                    1 << i
                    for i, floor in enumerate(individual)
                    if p == floor and mask & (1 << i)
                ),
                p,
                b,
            )
            for mask, (p, b) in supplies.items()
        ]
    else:
        offers = [(mask, p, b) for mask, (p, b) in supplies.items()]

    @lru_cache(None)
    def direct(live):
        if objective == "identify":
            return (0, names[live.bit_length() - 1]) if live.bit_count() == 1 else None
        return min(
            ((p, b) for mask, p, b in offers if mask & live == live), default=None
        )

    @lru_cache(None)
    def plan(live, depth):
        stats["subproblems"] += 1
        immediate = direct(live)
        best = (immediate[0], 0, immediate[1], 0, 0) if immediate else None
        if depth:
            for mask, (fee, bits) in tests.items():
                yes = live & mask
                if yes in (0, live) or (best and fee > best[0]):
                    continue
                left = plan(live ^ yes, depth - 1)
                right = plan(yes, depth - 1)
                if left is None or right is None:
                    continue
                candidate = (
                    fee + max(left[0], right[0]),
                    1 + max(left[1], right[1]),
                    bits,
                    mask,
                    fee,
                )
                if best is None or candidate < best:
                    best = candidate
        return best

    def choose(live, ceiling):
        # A costlier, shallower child can be free on a non-binding branch.
        # Compare *all* depth bounds at the current decision before tie-breaking.
        return min(
            (
                p
                for d in range(min(live.bit_count(), ceiling + 1))
                if (p := plan(live, d)) is not None
            ),
            default=None,
        )

    inputs = dict(
        version=2,
        rules=rules,
        test=test,
        deliver=deliver,
        objective=objective,
        budget=budget,
    )
    live = full
    ceiling = len(names) - 1
    spent = 0
    sources = set()
    for j in range(len(history) + 1):
        chosen = choose(live, ceiling)
        common = direct(live)
        active = {name: i for i, name in enumerate(names) if live & (1 << i)}
        result = dict(
            base,
            spent=spent,
            remaining=budget - spent,
            depth_limit=ceiling,
            survivors=list(active),
            immediate_cost=common[0] if common else None,
            individual_cost=None
            if objective == "identify"
            else {name: individual[i] for name, i in active.items()},
        )
        if chosen is None:
            require(j == len(history), "no authorized measurement plan to replay")
            return dict(result, reason="no_guaranteed_solution")
        charge, depth, bits, mask, fee = chosen
        result.update(cost=charge, probes=depth)
        if charge > budget - spent:
            require(j == len(history), "unsupported measurement beyond budget")
            return dict(result, reason="budget", shortfall=charge + spent - budget)
        if not depth:
            require(j == len(history), "no further measurement proposed")
            return dict(
                result,
                mode="decide",
                reason="goal_supported",
                action=bits,
                price=charge,
            )
        forecast = {name: int(bool(mask & (1 << i))) for name, i in active.items()}
        receipt = pin([inputs, history[:j], bits, fee, forecast, charge, depth])
        if j == len(history):
            return dict(
                result,
                mode="experiment",
                reason="lowest_guaranteed_cost",
                action=bits,
                price=fee,
                forecast=forecast,
                pin=receipt,
            )
        row = history[j]
        require(
            type(row) is dict
            and set(row) == {"pin", "action", "value", "source"}
            and row["pin"] == receipt
            and row["action"] == bits
            and type(row["value"]) is int
            and row["value"] in (0, 1)
            and type(row["source"]) is str
            and row["source"].isprintable()
            and 0 < len(row["source"].strip()) <= 256,
            "need matching proposal, receipt, source and binary reading",
        )
        source = row["source"].strip()
        require(source not in sources, "reused evidence reference")
        sources.add(source)
        spent += fee
        # Preserve the guarantee made before the reading, even when re-solving
        # the surviving branch alone would trade another reading for lower cost.
        ceiling = depth - 1
        live &= mask if row["value"] else full ^ mask
