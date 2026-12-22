"""Plan one or two deterministic experiments against an unrepresented mechanism."""

from functools import lru_cache
from typing import NamedTuple
from .plan import require

METHODS = ("advisor", "nominal", "short", "static", "fallback", "switch", "local")


class Point(NamedTuple):
    # Nominal and local are unnormalized. Floor is a minimum over signal paths.
    nominal: int
    floor: int
    local: int
    largest: int
    tree: object


def integer(x, a, b):
    return type(x) is int and a <= x <= b


def items(row, lo, hi):
    return type(row) is list and lo <= len(row) <= hi


def scale(row, n, lo, hi):
    return items(row, n, n) and all(integer(x, lo, hi) for x in row)


def validate(weights, gains, floors, costs, readings, budget, limit):
    require(
        items(weights, 2, 8) and scale(weights, len(weights), 1, 100),
        "two to eight positive integer weights",
    )
    require(
        items(gains, 2, 5) and all(scale(row, len(weights), 0, 100) for row in gains),
        "reward matrix required",
    )
    require(scale(floors, len(gains), 0, 100), "one guaranteed reward per action")
    require(
        any(min(row) == max(row) == f for row, f in zip(gains, floors)),
        "include a constant fallback with matching floor",
    )
    require(
        items(costs, 1, 6) and scale(costs, len(costs), 1, 30),
        "one to six positive fees",
    )
    require(
        items(readings, len(costs), len(costs))
        and all(scale(row, len(weights), 0, 1) for row in readings),
        "one binary prediction per world per probe",
    )
    require(
        integer(budget, 0, 60) and integer(limit, 0, 100),
        "budget 0 to 60 and omission ceiling 0 to 100",
    )


def pareto(rows):
    # In ascending floor order, the best possible nominal must decline strictly.
    out = []
    for row in sorted(rows, key=lambda x: (-x.nominal, -x.floor, x.largest)):
        if not out or row.floor > out[-1].floor:
            out.append(row)
    return tuple(out)


def merge(left, right, probe, fee, mass):
    # To increase min(left.floor,right.floor), advance each binding branch.
    # Advancing the other branch alone would only lose nominal value.
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = left[i], right[j]
        yield Point(
            a.nominal + b.nominal - fee * mass,
            min(a.floor, b.floor) - fee,
            a.local + b.local - 100 * fee * mass,
            max(a.largest, b.largest) + fee,
            [probe, a.tree, b.tree],
        )
        if a.floor <= b.floor:
            i += 1
        if b.floor <= a.floor:
            j += 1


def lower(row, total, limit):
    return min(
        100 * row.nominal, (100 - limit) * row.nominal + limit * row.floor * total
    )


def choose(weights, gains, floors, costs, readings, budget, limit, *, method="advisor"):
    validate(weights, gains, floors, costs, readings, budget, limit)
    require(method in METHODS, "invalid policy")
    total = sum(weights)
    indices = tuple(range(len(weights)))
    options = tuple(range(len(costs)))
    effort = 0

    def robust(row):
        return lower(row, total, limit), row.nominal, row.floor, -row.largest

    @lru_cache(None)
    def recurse(pool, credit, available, depth):
        nonlocal effort
        mass = sum(weights[i] for i in pool)
        candidates = []
        for a, g in enumerate(gains):
            nominal = sum(weights[i] * g[i] for i in pool)
            local = (100 - limit) * nominal + limit * floors[a] * mass
            candidates.append(Point(nominal, floors[a], local, 0, a))
        if depth and mass:
            for probe in available:
                fee = costs[probe]
                if fee > credit:
                    continue
                groups = [
                    tuple(i for i in pool if readings[probe][i] == bit)
                    for bit in (0, 1)
                ]
                if not all(groups):
                    # An unsupported branch could lose value. A constant forecast
                    # cannot improve the represented continuation and costs a fee.
                    continue
                remainder = tuple(x for x in available if x != probe)
                branches = [
                    recurse(group, credit - fee, remainder, depth - 1)
                    for group in groups
                ]
                candidates.extend(merge(*branches, probe, fee, mass))
        effort += len(candidates)
        if method == "local":
            return (
                max(
                    candidates, key=lambda x: (x.local, x.nominal, x.floor, -x.largest)
                ),
            )
        if method in ("nominal", "switch"):
            return (max(candidates, key=lambda x: (x.nominal, x.floor, -x.largest)),)
        return pareto(candidates)

    try:
        if method == "static":
            # Force the second purchase, if any, to be the same in both branches.
            # With only two available names enumeration of the first gives both orders.
            menus = [(i, j) for i in options for j in options if i < j] or [options]
            candidates = pareto(
                r for menu in menus for r in recurse(indices, budget, menu, 2)
            )
        elif method == "switch":
            nominal = recurse(indices, budget, options, 2)[0]
            direct = [
                Point(sum(w * x for w, x in zip(weights, g)), floors[i], 0, 0, i)
                for i, g in enumerate(gains)
            ]
            effort += len(direct)
            candidates = (nominal, max(direct, key=robust))
        else:
            depth = {"fallback": 0, "short": 1}.get(method, 2)
            candidates = recurse(indices, budget, options, depth)
        return max(candidates, key=robust), effort
    finally:
        recurse.cache_clear()
