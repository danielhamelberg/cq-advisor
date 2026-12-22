"""Resolve ties at the original estimates after minimizing the robust cost."""

from fractions import Fraction
from math import prod
from batch73.risk import worst, verify
from batch73.exact import require
from .table import TABLE


class Plan:
    def __init__(self, n, tree, bound):
        self.all = (1 << n) - 1
        self.tree = tree
        self.bound = bound

    def status(self, events):
        node = self.tree
        for mask, bit in events:
            require(
                type(node) is tuple
                and type(mask) is int
                and mask == node[0]
                and type(bit) is bool
            )
            node = node[1 + int(bit)]
        if type(node) is tuple:
            return node[0], 0, 0
        return 0, node, self.all ^ node


def select(p, f, limit, *, legacy=False):
    n = len(p)
    if n not in (2, 3):
        from batch73.select import select as general

        return general(p, f, limit, legacy=legacy)
    require(n <= limit <= n + 2 and type(limit) is int and len(f) == n)
    require(
        all(
            0 <= a <= b < 1
            and b > 0
            and (100 * a).denominator == (100 * b).denominator == 1
            for a, b in zip(f, p, strict=True)
        )
    )
    odds = [int(100 * x) for x in p]
    errors = [100 - int(100 * x) for x in f]
    weights = [
        prod(x if j & (1 << i) else 100 - x for i, x in enumerate(odds))
        for j in range(1 << n)
    ]
    pool = []
    best = 200 * n
    for price, costs, tree in TABLE[n, limit]:
        risk = 100 * price[0] + sum(
            x * y for x, y in zip(price[1:], errors, strict=True)
        )
        if risk > best or (risk == 200 * n and max(costs) > n):
            continue
        if risk < best:
            pool.clear()
            best = risk
        mean = sum(x * y for x, y in zip(weights, costs, strict=True))
        pool.append((mean, max(costs), costs, tree))
    nominal, depth, values, tree = min(pool)
    proof = worst(values, f)
    bound = verify(values, f, proof)
    require(bound == Fraction(best, 200) and bound <= n and depth <= limit)
    expected = str(Fraction(nominal, 100**n))
    part = dict(
        indices=list(range(n)), depth=depth, costs=list(values), certificate=proof
    )
    detail = dict(upper=str(bound), nominal=expected, depth=depth)
    return Plan(n, tree, bound), dict(
        expected=expected,
        upper=str(bound),
        depth=depth,
        source="compact",
        parts=[part],
        comparisons=dict(
            compact=detail, individual=dict(upper=str(n), nominal=str(n), depth=n)
        ),
    )
