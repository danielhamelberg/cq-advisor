"""Plan paid checks with exact marginal chances and unknown dependence.

A positive bit means independently established usable evidence under the
caller's rule. This module cannot establish that fact itself.
"""

from fractions import Fraction as Q
from functools import lru_cache
from itertools import combinations, product
from math import prod
import re

from .plan import require

DIRECT = "outside"


def compatible(readings, state):
    hits = {r for r, b in zip(readings, state) if b == 1}
    if len(hits) != 1:
        return None
    target = next(iter(hits))
    if any(b == -1 and v != target for v, b in zip(readings, state)):
        return None
    return target


def plans(readings, fees, direct, cap=None):
    """Prune only componentwise dominated path costs, preserving an earliest plan."""
    require(cap is None or cap >= direct, "all missing requires outside measurement")
    n = len(readings)
    worlds = tuple(product((0, 1), repeat=n))

    @lru_cache(None)
    def visit(s):
        group = [
            w
            for w in worlds
            if all(bit == -1 or w[i] == bit for i, bit in enumerate(s))
        ]
        value = compatible(readings, s)
        if value is not None:
            return [((0,) * len(group), ("value", value))]
        rows = {(direct,) * len(group): DIRECT}
        for i, b in enumerate(s):
            if b != -1 or fees[i] >= direct:
                continue
            no, yes = [visit(s[:i] + (v,) + s[i + 1 :]) for v in (0, 1)]
            for (left, miss), (right, hit) in product(no, yes):
                parts = iter(left), iter(right)
                cost = tuple(fees[i] + next(parts[w[i]]) for w in group)
                if cap is not None and max(cost) > cap:
                    continue
                if any(all(u <= v for u, v in zip(row, cost)) for row in rows):
                    continue
                for other in list(rows):
                    if all(u <= v for u, v in zip(cost, other)):
                        del rows[other]
                rows[cost] = (i, miss, hit)
        return list(rows.items())

    try:
        return visit((-1,) * n)
    finally:
        visit.cache_clear()


@lru_cache(3)
def bases(n):
    """Invert nonsingular mass/marginal columns, independent of the probabilities."""
    worlds = list(product((0, 1), repeat=n))
    basis = []
    for columns in combinations(range(len(worlds)), n + 1):
        a = []
        for i in range(n + 1):
            a.append(
                [Q((1, *worlds[j])[i]) for j in columns]
                + [Q(i == k) for k in range(n + 1)]
            )
        for k in range(n + 1):
            pivot = next((i for i in range(k, n + 1) if a[i][k]), None)
            if pivot is None:
                break
            a[k], a[pivot] = a[pivot], a[k]
            scale = a[k][k]
            a[k] = [v / scale for v in a[k]]
            for i in range(n + 1):
                if i != k and a[i][k]:
                    a[i] = [x - a[i][k] * y for x, y in zip(a[i], a[k])]
        else:
            basis.append((columns, tuple(tuple(row[n + 1 :]) for row in a)))
    return tuple(basis)


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


@lru_cache(128)
def vertices(p):
    rhs = (Q(1), *p)
    answer = set()
    for indices, inverse in bases(len(p)):
        row = [Q(0)] * (2 ** len(p))
        for i, coeff in zip(indices, inverse):
            value = dot(coeff, rhs)
            if value < 0:
                break
            row[i] = value
        else:
            answer.add(tuple(row))
    require(answer, "infeasible marginals")
    return tuple(sorted(answer))


def independent(p):
    return tuple(
        prod(chance if b else 1 - chance for b, chance in zip(w, p))
        for w in product((0, 1), repeat=len(p))
    )


def solve_matrix(matrix):
    """Minimize the largest expected cost over columns. Return both witnesses.

    Scale nonnegative policy weights so each column costs at most one, then
    maximize their sum. Dual slack prices give an adverse law. Bland pivots.
    """
    k, m = len(matrix), len(matrix[0])
    rows = [
        [Q(matrix[i][j]) for i in range(k)] + [Q(h == j) for h in range(m)] + [Q(1)]
        for j in range(m)
    ]
    objective = [Q(-1)] * k + [Q(0)] * (m + 1)
    basic = list(range(k, k + m))
    for _ in range(10000):
        entering = next((i for i, v in enumerate(objective[:-1]) if v < 0), None)
        if entering is None:
            break
        _, _, j = min(
            (row[-1] / row[entering], basic[j], j)
            for j, row in enumerate(rows)
            if row[entering] > 0
        )
        pivot = rows[j][entering]
        rows[j] = [v / pivot for v in rows[j]]
        basic[j] = entering
        for h, row in enumerate([*rows, objective]):
            if h != j and row[entering]:
                factor = row[entering]
                row[:] = [v - factor * u for v, u in zip(row, rows[j])]
    else:
        raise ValueError("solver limit, withhold recommendation")
    value = 1 / objective[-1]
    weights = [Q(0)] * k
    for i, row in zip(basic, rows):
        if i < k:
            weights[i] = row[-1] * value
    dual = [u * value for u in objective[k : k + m]]
    require(
        sum(weights) == sum(dual) == 1 and min(*weights, *dual) >= 0, "invalid mixture"
    )
    require(
        max(dot(weights, col) for col in zip(*matrix))
        == value
        == min(dot(row, dual) for row in matrix),
        "primal/dual disagreement",
    )
    return value, weights, dual


def analyze(values, fees, p, direct, cap=None):
    rows = plans(tuple(values), tuple(fees), direct, cap)
    laws = vertices(tuple(p))
    nominal = independent(p)
    matrix = [[dot(c, m) for m in laws] for c, _ in rows]
    upper = [max(r) for r in matrix]
    fixed = min(range(len(rows)), key=lambda i: (upper[i], max(rows[i][0]), i))
    ordinary = min(
        range(len(rows)), key=lambda i: (dot(rows[i][0], nominal), max(rows[i][0]), i)
    )
    best, mix, dual = solve_matrix(matrix)
    adverse = tuple(dot(dual, v) for v in zip(*laws))
    if best == upper[fixed]:
        mix = [Q(i == fixed) for i in range(len(rows))]
    return rows, upper, ordinary, fixed, best, mix, adverse


def show(tree):
    if tree == DIRECT:
        return {"action": "outside_measurement"}
    if tree[0] == "value":
        return {"action": "conditional_value", "reading": tree[1]}
    return {"check": tree[0], "miss": show(tree[1]), "hit": show(tree[2])}


def advise(records, direct, cap=None, private_mix=False):
    require(
        type(records) is list and 1 <= len(records) <= 3,
        "supply one to three distinct record IDs",
    )
    require(type(direct) is int and 1 <= direct <= 10**6, "invalid outside price")
    require(
        cap is None or type(cap) is int and 0 <= cap <= 4 * 10**6, "invalid path cap"
    )
    require(type(private_mix) is bool, "private_mix must be true or false")
    for row in records:
        require(
            type(row) is dict
            and row.keys() == {"id", "value", "usable_pct", "fee"}
            and type(row["id"]) is str
            and re.fullmatch("[a-z][a-z0-9_]{0,31}", row["id"])
            and type(row["value"]) is str
            and re.fullmatch("[A-Za-z0-9_-]{1,32}", row["value"])
            and type(row["usable_pct"]) is int
            and 0 < row["usable_pct"] < 100
            and type(row["fee"]) is int
            and 1 <= row["fee"] <= 10**6,
            "invalid record, percentage or fee",
        )
    require(
        len({r["id"] for r in records}) == len(records), "merge aliases before planning"
    )
    output = dict(
        advisory_only=True,
        provisional=True,
        checks_use_zero_based_indices=True,
        assumptions="Complete inventory. A paid check establishes scope and integrity. A single uncontested usable value suffices. Outside measurement is definitive. One unknown joint law governs the path.",
    )
    if cap is not None and cap < direct:
        return dict(
            output, mode="unresolved", reason="all missing requires outside measurement"
        )
    p = tuple(Q(r["usable_pct"], 100) for r in records)
    values = [r["value"] for r in records]
    fees = [r["fee"] for r in records]
    rows, bounds, ordinary, fixed, best, mix, adverse = analyze(
        values, fees, p, direct, cap
    )
    selected = mix if private_mix else [Q(i == fixed) for i in range(len(rows))]
    entries = [
        dict(weight=str(w), plan=show(rows[i][1])) for i, w in enumerate(selected) if w
    ]
    maximum = max(max(rows[i][0]) for i, w in enumerate(selected) if w)
    chosen_law = (
        adverse
        if private_mix
        else max(vertices(p), key=lambda law: dot(rows[fixed][0], law))
    )
    return dict(
        output,
        mode="inactive"
        if len(entries) == 1 and entries[0]["plan"] == show(DIRECT)
        else "plan",
        alternatives=entries,
        worst_expectation=str(best if private_mix else bounds[fixed]),
        worst_path=maximum,
        deterministic_bound=str(bounds[fixed]),
        mixed_bound=str(best),
        independence_plan_bound=str(bounds[ordinary]),
        outside_fee=direct,
        condition="A mixture requires private randomization before checking, independent of the world. Follow the selected tree. Replanning against new worst cases can change its guarantee.",
        world_order=["".join(z) for z in product("01", repeat=len(records))],
        limiting_law=[str(v) for v in chosen_law],
        mixed_lower_law=[str(v) for v in adverse],
        interpretation="Bits correspond to input records in order. One means usable. limiting_law realizes the selected bound in the closure. mixed_lower_law gives a lower bound against all cap-feasible policies. Sparse laws are limits under full support.",
    )
