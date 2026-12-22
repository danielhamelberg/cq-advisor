"""Budgeted experiments allowing an unknown unreliable source.

A source can contradict itself. Different probes attributed to a single source
share the same fault allowance. Never infer that a source is trusted.
"""

from functools import lru_cache
from itertools import combinations


def valid_text(s):
    return type(s) is str and 1 <= len(s) <= 40 and bool(s.strip()) and s.isprintable()


def validate(case):
    if type(case) is not dict or set(case) != {"labels", "probes", "budget", "limit"}:
        raise ValueError("supply labels, probes, budget and limit")
    labels, probes = case["labels"], case["probes"]
    if (
        type(labels) is not list
        or not 1 <= len(labels) <= 8
        or not all(map(valid_text, labels))
    ):
        raise ValueError("one to eight hypothesis labels required")
    if type(probes) is not list or len(probes) > 10:
        raise ValueError("at most ten binary experiments")
    for p in probes:
        if (
            type(p) is not dict
            or set(p) != {"source", "cost", "values"}
            or not valid_text(p["source"])
            or type(p["cost"]) is not int
            or not 1 <= p["cost"] <= 1000
            or type(p["values"]) is not str
            or len(p["values"]) != len(labels)
            or not set(p["values"]) <= {"0", "1"}
        ):
            raise ValueError("invalid experiment or missing forecast")
    for k, bound in (("limit", 5), ("budget", 5000)):
        if type(case[k]) is not int or not 0 <= case[k] <= bound:
            raise ValueError("invalid limit or budget")


def solve(case, observations=(), *, method="advisor"):
    """Build an adaptive policy. Guarantee is conditional on complete inputs."""
    validate(case)
    if method not in ("advisor", "greedy", "static"):
        raise ValueError("unknown search")
    if type(observations) not in (tuple, list) or len(observations) > case["limit"]:
        raise ValueError("invalid observation history")
    labels, probes = case["labels"], case["probes"]
    costs = [p["cost"] for p in probes]
    sources = [p["source"] for p in probes]
    impossible = case["budget"] + 1
    unresolved = {"unresolved": True}

    # For each possible hypothesis retain which group already contradicted it.
    def update(state, i, bit):
        group = sources[i]
        values = probes[i]["values"]
        return tuple(
            (w, bad if values[w] == bit else group)
            for w, bad in state
            if values[w] == bit or bad in (None, group)
        )

    def children(state, i):
        return {bit: child for bit in "01" if (child := update(state, i, bit))}

    start = tuple((w, None) for w in range(len(labels)))
    menu = tuple(range(len(probes)))
    funds, limit = case["budget"], case["limit"]
    for entry in observations:
        if (
            type(entry) is not dict
            or set(entry) != {"probe", "value", "source"}
            or type(entry["probe"]) is not int
            or entry["probe"] not in menu
            or entry["value"] not in ("0", "1")
            or entry["source"] != sources[entry["probe"]]
        ):
            raise ValueError("expected a fresh reading with matching source")
        i = entry["probe"]
        menu = tuple(j for j in menu if j != i)
        funds -= costs[i]
        limit -= 1
        if funds < 0:
            raise ValueError("reading cost exceeds budget")
        start = update(start, i, entry["value"])

    def rivals(state):
        return [
            (a, b) for a, b in combinations(state, 2) if labels[a[0]] != labels[b[0]]
        ]

    def lower(pairs, available, slots):
        # A rival pair can mimic each other until differences occur on more
        # fresh groups than their combined remaining fault allowances.
        bound = 0
        for (u, s), (v, t) in pairs:
            count = 1 + (s is None) + (t is None)
            if count > slots:
                return impossible
            price = {}
            for i in available:
                group = sources[i]
                if group in (s, t):
                    continue
                row = probes[i]["values"]
                if row[u] != row[v]:
                    price[group] = min(price.get(group, impossible), costs[i])
            if len(price) < count:
                return impossible
            bound = max(bound, sum(sorted(price.values())[:count]))
        return bound

    def choose(pairs, available):
        def score(i):
            v = probes[i]["values"]
            hits = sum(
                sources[i] not in (s, t) and v[u] != v[w] for (u, s), (w, t) in pairs
            )
            return (-hits / costs[i], costs[i], i)

        return sorted(available, key=score)

    def fixed_order(state, order):
        if not rivals(state):
            return {"decision": labels[state[0][0]]}
        if not order:
            return unresolved
        i = order[0]
        return {
            "probe": i,
            **{b: fixed_order(sub, order[1:]) for b, sub in children(state, i).items()},
        }

    def static(pairs):
        price, best = impossible, None
        for size in range(1, min(len(menu), limit) + 1):
            for subset in combinations(menu, size):
                total = sum(costs[i] for i in subset)
                if (
                    total <= funds
                    and total < price
                    and lower(pairs, subset, size) <= total
                ):
                    price, best = total, subset
        return fixed_order(start, choose(pairs, best)) if best else unresolved

    @lru_cache(maxsize=16384)
    def search(state, available, left, budget):
        pairs = rivals(state)
        if not pairs:
            return 0, {"decision": labels[state[0][0]]}
        minimum = lower(pairs, available, left)
        if minimum > budget:
            return impossible, unresolved
        best_price, best = impossible, unresolved
        for i in choose(pairs, available):
            cost = costs[i]
            if cost > budget or cost >= best_price:
                continue
            rest = tuple(j for j in available if j != i)
            candidate = {"probe": i}
            worst = 0
            for b, sub in children(state, i).items():
                charge, tree = search(sub, rest, left - 1, budget - cost)
                worst = max(worst, charge)
                candidate[b] = tree
                if method == "advisor" and cost + worst >= best_price:
                    break
            if method == "greedy":
                return min(impossible, cost + worst), candidate
            if cost + worst < best_price:
                best_price, best = cost + worst, candidate
                if best_price == minimum:
                    break
        return best_price, best

    pairs = rivals(start)
    if not start:
        tree = {"conflict": True}
    elif not pairs:
        tree = {"decision": labels[start[0][0]]}
    elif method == "static":
        tree = static(pairs)
    else:
        _, tree = search(start, menu, limit, funds)

    def cost_of(tree):
        if "probe" not in tree:
            return 0
        return costs[tree["probe"]] + max(cost_of(tree[b]) for b in "01" if b in tree)

    def complete(tree):
        if "probe" not in tree:
            return "decision" in tree
        return all(complete(tree[b]) for b in "01" if b in tree)

    return dict(
        advisory_only=True,
        mode="review"
        if not start
        else "experiment"
        if "probe" in tree
        else "decide"
        if "decision" in tree
        else "unresolved",
        survivors=[w for w, _ in start],
        required_faults=[
            dict(hypothesis=w, source=s) for w, s in start if s is not None
        ],
        spent=case["budget"] - funds,
        remaining=funds,
        remaining_slots=limit,
        method=method,
        conditional_coverage=complete(tree),
        worst_additional_charge=cost_of(tree),
        policy=tree,
        states_searched=search.cache_info().misses,
        scope="Assumes a listed hypothesis and at most one unreliable source group. Source identities must be checked independently.",
    )
