"""Find a minimum worst-case cost witness of information lost at an interface."""

from collections import Counter
import hashlib
import json

if __package__ == "addon61":
    from addon60.consult import code, integer, shape, require
else:
    from .consult import code, integer, shape, require


def advise(d):
    shape(d, "version scope reviewed deterministic budget rows observations")
    require(integer(d["version"]) == 1)
    scope = code(d["scope"])
    for k in ("reviewed", "deterministic"):
        require(type(d[k]) is bool)
    budget = integer(d["budget"], 0, 10**12)
    rows = d["rows"]
    observations = d["observations"]
    require(
        type(rows) is list
        and 1 <= len(rows) <= 4096
        and type(observations) is list
        and len(observations) <= len(rows)
    )
    contract = hashlib.sha256(
        json.dumps(
            {k: v for k, v in d.items() if k != "observations"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    by_id = {}
    groups = {}
    costs = {}
    for i, r in enumerate(rows):
        shape(r, "id input expected cost")
        key = code(r["id"])
        require(key not in by_id)
        by_id[key] = r
        costs[key] = (integer(r["cost"], 1), i, key)
        groups.setdefault(code(r["input"]), {}).setdefault(
            code(r["expected"]), []
        ).append(key)
    seen = set()
    paid = 0
    received = {}
    failures = []
    unstable = stale = False
    for obs in observations:
        shape(obs, "contract id output")
        key = code(obs["id"])
        require(key in by_id and key not in seen and type(obs["contract"]) is str)
        stale |= obs["contract"] != contract
        seen.add(key)
        paid += costs[key][0]
        row = by_id[key]
        y = code(obs["output"])
        unstable |= received.setdefault(row["input"], y) != y
        if row["expected"] != y:
            failures.append(key)
    base = dict(
        scope=scope,
        contract=contract,
        authority=False,
        advisory_only=True,
        provisional=True,
    )

    def result(mode, reason, **payload):
        return dict(base, mode=mode, reason=reason, **payload)

    if stale:
        return result("review", "contract_changed")
    base.update(spent=paid, remaining=budget - paid)
    if unstable:
        return result("review", "inconsistent_outputs")
    if paid > budget:
        return result("review", "over_budget")
    if not d["reviewed"] or not d["deterministic"]:
        return result("review", "unconfirmed_assumptions")
    possible = []
    minimum = 0
    conflicts = 0
    for view, classes in groups.items():
        counts = Counter({k: len(v) for k, v in classes.items()})
        most = counts[received[view]] if view in received else max(counts.values())
        minimum += sum(counts.values()) - most
        if len(classes) < 2:
            continue
        conflicts += 1
        left = sorted(
            min(costs[i] for i in ids)
            for name, ids in classes.items()
            if name != received.get(view)
        )
        order = left[: 1 if view in received else 2]
        possible.append((sum(c for c, _, _ in order), len(order), order))
    base.update(conflict_groups=conflicts, minimum_wrong=minimum)
    if failures:
        return result("stop", "observed_mismatch", failed=failures)
    if not possible:
        return result("inactive", "no_implied_failure")
    amount, steps, order = min(possible)
    base.update(required=amount, steps=steps)
    if paid + amount > budget:
        return result("inactive", "insufficient_budget")
    return result(
        "check", "conditional_witness", next_id=order[0][2], price=order[0][0]
    )
