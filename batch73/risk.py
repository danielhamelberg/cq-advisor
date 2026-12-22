"""Check costs under arbitrary dependence, using only reviewed error ceilings."""

from fractions import Fraction as Q
from math import prod
from .exact import require


def lengths(plan):
    return [len(plan.run(lambda m: (m & v) == m)["events"]) for v in range(1 << plan.n)]


def independent(values, p):
    return sum(
        v * prod(x if j & (1 << i) else 1 - x for i, x in enumerate(p))
        for j, v in enumerate(values)
    )


def worst(values, lower):
    """Eliminate all-correct mass and start with the slack variables in the basis."""
    n = len(lower)
    require(1 <= n <= 5 and len(values) == 1 << n)
    require(all(type(v) is int and v >= 0 for v in values))
    lower = list(map(Q, lower))
    require(all(0 <= p <= 1 for p in lower))
    full = len(values) - 1
    # In the tableau a variable names a nonempty error mask.
    costs = [values[full ^ bad] - values[full] for bad in range(1, full + 1)]
    rhs = [Q(1)] + [1 - p for p in lower]
    basis = [full + i for i in range(n + 1)]
    rows = []
    for i, b in enumerate(rhs):
        col = [Q(int(i == 0 or bool(k & (1 << (i - 1))))) for k in range(1, full + 1)]
        rows.append(col + [Q(int(i == j)) for j in range(n + 1)] + [b])
    rows.append([Q(-x) for x in costs] + [Q(0)] * (n + 2))
    steps = 0
    visited = set()
    while True:
        j = next((k for k, v in enumerate(rows[-1][:-1]) if v < 0), None)
        if j is None:
            break
        require(tuple(basis) not in visited)
        visited.add(tuple(basis))
        _, _, i = min(
            (r[-1] / r[j], basis[i], i) for i, r in enumerate(rows[:-1]) if r[j] > 0
        )
        basis[i] = j
        pivot = rows[i][j]
        rows[i] = [x / pivot for x in rows[i]]
        for k, r in enumerate(rows):
            if k != i and r[j]:
                rows[k] = [x - r[j] * y for x, y in zip(r, rows[i], strict=True)]
        steps += 1
    dist = [Q(0)] * (full + 1)
    for k, j in enumerate(basis):
        if j < full:
            dist[full ^ (j + 1)] = rows[k][-1]
    dist[full] = 1 - sum(dist)
    dual = rows[-1][full:-1]
    bound = values[full] + rows[-1][-1]
    return dict(
        bound=str(bound),
        offset=str(values[full] + dual[0]),
        penalties=list(map(str, dual[1:])),
        support=[[k, str(v)] for k, v in enumerate(dist) if v],
        steps=steps,
    )


def verify(values, lower, certificate):
    """A feasible distribution and an upper bound agreeing exactly imply optimality."""
    n = len(lower)
    origin = Q(certificate["offset"])
    fines = [Q(v) for v in certificate["penalties"]]
    require(len(fines) == n and min(fines) >= 0 and len(values) == 1 << n)
    probs = [Q(0)] * len(values)
    for k, v in certificate["support"]:
        require(type(k) is int and 0 <= k < len(values) and not probs[k] and Q(v) > 0)
        probs[k] = Q(v)
    require(sum(probs) == 1)
    for i, p in enumerate(lower):
        require(
            0 <= p <= 1 and sum(v for j, v in enumerate(probs) if j & (1 << i)) >= p
        )
    for k, c in enumerate(values):
        require(origin + sum(v for i, v in enumerate(fines) if not k & (1 << i)) >= c)
    attained = sum(v * c for v, c in zip(probs, values, strict=True))
    maximum = origin + sum((1 - p) * v for p, v in zip(lower, fines, strict=True))
    require(attained == maximum == Q(certificate["bound"]))
    return maximum
