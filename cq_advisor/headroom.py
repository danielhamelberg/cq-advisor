"""Exact ceilings on simulated improvement, grouped by what an actor can see."""

import re
from .plan import require

LIMIT = 20_000
BIG = 10**9


def _integer(x, lo=0, hi=BIG):
    return type(x) is int and lo <= x <= hi


def _name(x):
    return type(x) is str and bool(re.fullmatch(r"[a-z][a-z0-9_]{0,47}", x))


def _validate(
    methods, records, cap, setup, overhead, minimum_gain, scope, extra, protect
):
    require(scope == "simulation", "only simulated outcomes are accepted")
    require(
        type(methods) is list
        and 2 <= len(methods) <= 6
        and methods[0] == "direct"
        and all(_name(x) for x in methods)
        and len(set(methods)) == len(methods),
        "supply two to six distinct methods starting with direct",
    )
    require(
        type(records) is list and 1 <= len(records) <= 96, "expected one to 96 records"
    )
    require(
        _integer(cap, hi=LIMIT)
        and _integer(setup)
        and _integer(overhead)
        and _integer(minimum_gain, 1, 10**15),
        "invalid cost, cap or gain target",
    )
    require(
        type(protect) is bool and (extra is None or _integer(extra)),
        "invalid protection or per-use allowance",
    )
    used = set()
    for r in records:
        require(
            type(r) is dict
            and r.keys() == {"unit", "seen", "count", "outcomes"}
            and _name(r["unit"])
            and r["unit"] not in used
            and _name(r["seen"])
            and _integer(r["count"], 1, 1000),
            "invalid or duplicated unit or information group",
        )
        used.add(r["unit"])
        os = r["outcomes"]
        require(
            type(os) is list and len(os) == len(methods) and os[0] is not None,
            "every unit needs direct and one slot per alternative",
        )
        for entry in os:
            require(
                entry is None
                or type(entry) is list
                and len(entry) == 2
                and all(_integer(x) for x in entry),
                "use [value, cost] or null for an unavailable alternative",
            )


def _options(rows, base, extra, overhead, protect):
    for i in range(base):
        score = cost = affected = 0
        for r in rows:
            outcome = r["outcomes"][i]
            if outcome is None:
                break
            v, c = outcome
            v0, c0 = r["outcomes"][0]
            if protect and v < v0 or extra is not None and c + overhead > c0 + extra:
                break
            score += r["count"] * v
            cost += r["count"] * c
            if i:
                affected += r["count"]
        else:
            yield cost, -score, affected, i


def _solve(rows, key, base, cap, fixed, extra, overhead, protect, direct):
    groups = {}
    for r in rows:
        groups.setdefault(r[key], []).append(r)
    keys = sorted(groups)
    # Displayed histories must receive the same decision. Charge every use
    # when routing is active, even the ones eventually sent to direct.
    front = {fixed: (0, 0, 0)} if fixed <= cap else {}
    attempts = 0
    for name in keys:
        choices = list(_options(groups[name], base, extra, overhead, protect))
        next_at = {}
        for paid, (loss, n, path) in front.items():
            for fee, delta, num, i in choices:
                attempts += 1
                cost = paid + fee
                if cost > cap:
                    continue
                rank = (loss + delta, n + num, path * base + i)
                if cost not in next_at or rank < next_at[cost]:
                    next_at[cost] = rank
        # A cheaper partial rule with at least the same score dominates
        # regardless of the remaining groups. Equal prices use the tie rule.
        best = None
        front = {}
        for cost in sorted(next_at):
            rank = next_at[cost]
            if best is None or rank[0] < best:
                front[cost] = rank
                best = rank[0]
        if not front:
            break
    # A hypothetical activated all-direct path cannot beat the ordinary
    # direct policy. Restore the latter with no routing or setup fee.
    value0, fee0 = direct
    feasible = [(-value0, fee0, 0, 0)]
    feasible.extend(
        (loss, cost, n, path) for cost, (loss, n, path) in front.items() if n
    )
    loss, cost, uses, path = min(feasible)
    mapping = {}
    for name in reversed(keys):
        path, i = divmod(path, base)
        mapping[name] = i
    return -loss, cost, uses, dict(sorted(mapping.items())), attempts, feasible


def advise(
    methods,
    records,
    cap,
    setup,
    overhead,
    minimum_gain,
    scope,
    extra=None,
    protect=False,
):
    """Empirical upper bound for fixed choices on a supplied table. No proof of transfer."""
    _validate(
        methods, records, cap, setup, overhead, minimum_gain, scope, extra, protect
    )
    direct = tuple(
        sum(r["count"] * r["outcomes"][0][j] for r in records) for j in (0, 1)
    )
    value0, fee0 = direct
    require(fee0 <= cap, "direct must fit the comparison cap")
    count = sum(r["count"] for r in records)
    fixed = setup + overhead * count
    args = len(methods), cap, fixed, extra, overhead, protect, direct
    value, cost, uses, plan, attempts, options = _solve(records, "seen", *args)
    if len(plan) == len(records):
        upper, steps = value, 0
    else:
        upper, _, _, _, steps, _ = _solve(records, "unit", *args)
    goal = value0 + minimum_gain
    spend = min((c for loss, c, n, k in options if -loss >= goal), default=None)
    impacts = {"wins": 0, "losses": 0, "ties": 0, "added": 0, "lost": 0}
    for r in records:
        i = plan[r["seen"]]
        delta = r["outcomes"][i][0] - r["outcomes"][0][0]
        freq = r["count"]
        impacts["wins" if delta > 0 else "losses" if delta < 0 else "ties"] += freq
        impacts["added"] += max(0, delta) * freq
        impacts["lost"] += max(0, -delta) * freq
    reason = (
        "target_possible_in_replay"
        if value >= goal
        else "indistinguishable_cases"
        if upper >= goal
        else "insufficient_available_gain"
    )
    return dict(
        advisory_only=True,
        provisional=True,
        scope="simulation",
        mode="experiment" if value >= goal else "inactive",
        reason=reason,
        direct_value=value0,
        direct_cost=fee0,
        minimum_gain=minimum_gain,
        value=value,
        cost=cost,
        gain=value - value0,
        clairvoyant=upper,
        minimum_target_cost=spend,
        information_gap=upper - value,
        plan={k: methods[i] for k, i in plan.items()},
        changed_invocations=uses,
        total_invocations=count,
        impacts=impacts,
        transitions=attempts + steps,
        limit="In-sample ceilings using supplied outcomes and observation groups. A better result needs fresh independent evidence. The unit ceiling uses inaccessible identities. No selection is authorized.",
        recommendation=(
            "Freeze the rule and compare it with direct on new independent groups, charging acquisition and verification."
            if value >= goal
            else "Price a new observable distinction before fitting a rule."
            if upper >= goal
            else "Keep direct. Check whether a different action or lower cost can change the ceiling."
        ),
    )
