"""One optional noisy measurement before a capped set of recommendations.

Scores use exact integer millionths. All supplied probabilities are integer
percentages. No external actions, labels, history or private state.
"""

from itertools import combinations
from math import gcd
from .plan import require

UNIT = 1_000_000


def natural(x, limit=1_000_000, minimum=0):
    return type(x) is int and minimum <= x <= limit


def validate(items, slots, budget, assumption):
    require(type(items) is list and 1 <= len(items) <= 8, "need one to eight items")
    require(
        natural(slots, len(items)) and natural(budget),
        "invalid change count or price cap",
    )
    require(
        assumption in ("unknown", "independent"), "state how item dependence is treated"
    )
    for item in items:
        require(
            type(item) is dict
            and set(item) == {"prob", "gain", "loss", "cost", "check"},
            "unexpected item fields",
        )
        require(
            natural(item["prob"], 100)
            and natural(item["gain"], minimum=1)
            and natural(item["loss"], minimum=1)
            and natural(item["cost"]),
            "invalid probability, payoff or price",
        )
        a = item["check"]
        if a is not None:
            require(
                type(a) is dict
                and set(a) == {"sensitivity", "false_positive", "fee"}
                and natural(a["sensitivity"], 100)
                and natural(a["false_positive"], 100)
                and natural(a["fee"], minimum=1),
                "invalid conditional check",
            )


def fraction(value):
    factor = gcd(value, UNIT)
    return [value // factor, UNIT // factor]


def masses(items, k, assumption):
    # For each item j, bound P(Xj=1, Y=1) using the overlap with checked Xk.
    # Conditional on Xk, the binary channel is independent of every other item.
    q = items[k]["prob"]
    channel = items[k]["check"]
    t, f = channel["sensitivity"], channel["false_positive"]
    y = 100 * (q * t + (100 - q) * f)
    bounds = []
    for j, item in enumerate(items):
        p = item["prob"]
        if j == k:
            lo = hi = q * 100
        elif assumption == "independent":
            lo = hi = p * q
        else:
            lo, hi = max(0, p + q - 100) * 100, min(p, q) * 100
        v, w = f * p * 100 + (t - f) * lo, f * p * 100 + (t - f) * hi
        bounds.append((min(v, w), max(v, w)))
    return y, bounds


def branch_menu(items, slots, budget):
    for size in range(slots + 1):
        for ids in combinations(range(len(items)), size):
            cost = sum(items[j]["cost"] for j in ids)
            if cost <= budget:
                yield ids, cost, sum(1 << j for j in ids)


def gain(item, truth, mass):
    return (item["gain"] + item["loss"]) * truth - (item["loss"] + item["cost"]) * mass


def direct(items, slots, budget):
    values = [gain(i, i["prob"] * 10_000, UNIT) for i in items]
    return min(
        (-sum(values[k] for k in ids), cost, len(ids), ids)
        for ids, cost, _ in branch_menu(items, slots, budget)
    )


def contingent(items, slots, budget, k, assumption):
    fee = items[k]["check"]["fee"]
    if fee > budget:
        return None
    y, bounds = masses(items, k, assumption)
    if y in (0, UNIT):
        return None
    # A branch-specific choice contributes its least possible joint mass.
    # If chosen on both branches the two masses must sum to the known marginal.
    yes = [gain(row, lo, y) for row, (lo, hi) in zip(items, bounds)]
    no = [
        gain(row, row["prob"] * 10_000 - hi, UNIT - y)
        for row, (lo, hi) in zip(items, bounds)
    ]
    extra = [
        (row["gain"] + row["loss"]) * (hi - lo) for row, (lo, hi) in zip(items, bounds)
    ]
    menu = list(branch_menu(items, slots, budget - fee))
    a = [(ids, c, mask, sum(yes[j] for j in ids)) for ids, c, mask in menu]
    b = [(ids, c, mask, sum(no[j] for j in ids)) for ids, c, mask in menu]
    shared = {mask: sum(extra[j] for j in ids) for ids, c, mask in menu}
    # Ties prefer a lower expected expense, fewer selected items, then stable IDs.
    best = min(
        (
            fee * UNIT - v - w - shared[m & n],
            fee * UNIT + u * y + z * (UNIT - y),
            len(i) + len(j),
            i,
            j,
            u,
            z,
        )
        for i, u, m, v in a
        for j, z, n, w in b
    )
    return best, y, len(menu) ** 2


def plan(items, slots, budget, assumption="unknown"):
    validate(items, slots, budget, assumption)
    negative, price, count, choice = direct(items, slots, budget)
    best = (negative, 0, price * UNIT, count, -1, choice, choice, price, price, None)
    diagnostics = []
    for k, item in enumerate(items):
        test = item["check"]
        if test is None:
            continue
        result = contingent(items, slots, budget, k, assumption)
        if result is None:
            diagnostics.append(
                dict(probe=k, reason="budget" if test["fee"] > budget else "constant")
            )
            continue
        (neg, expected, n, a, b, c, d), y, size = result
        diagnostics.append(
            dict(
                probe=k,
                increment=fraction(negative - neg),
                policies=size,
                prob_yes=fraction(y),
            )
        )
        option = (neg, 1, expected, n, k, a, b, c + test["fee"], d + test["fee"], y)
        if option < best:
            best = option
    neg, paid, expected, n, k, a, b, c, d, y = best
    return dict(
        advisory_only=True,
        assumption=assumption,
        probe=k if paid else None,
        yes=list(a),
        no=list(b),
        value=fraction(-neg),
        expected_expense=fraction(expected),
        price_yes=c,
        price_no=d,
        prob_yes=fraction(y) if paid else None,
        direct=list(choice),
        direct_value=fraction(-negative),
        improvement=fraction(negative - neg),
        diagnostics=diagnostics,
    )
