"""Optimal and simple stopping trees for independent binary observations."""

from functools import lru_cache
from itertools import permutations
from .engine import require

PROMISES = ("plan", "people", "value")


def pivotal(leaders, n):
    require(len(leaders) == 1 << n)
    result = {}
    for i in range(n):
        bit = 1 << i
        changed = [
            m for m, x in enumerate(leaders) if not m & bit and x != leaders[m | bit]
        ]
        if changed:
            result[i] = changed[0]
    return result


def acceptable(values, cohorts, mode):
    require(mode in PROMISES and len(values) == len(cohorts))
    rows = []
    for scores, served in zip(values, cohorts, strict=True):
        top = max(scores)
        win = scores.index(top)
        flags = 0
        for i, v in enumerate(scores):
            if (
                i == win
                or v == top
                and (mode == "value" or mode == "people" and served[i] == served[win])
            ):
                flags |= 1 << i
        rows.append(flags)
    return rows


def policies(allowed, leaders, importance, prices=None, include_fixed=True):
    """Bits index possible actions. Rows of allowed are indexed by binary state."""
    n = len(importance)
    require(0 <= n <= 8 and len(allowed) == len(leaders) == 1 << n)
    require(all(type(x) is int and x > 0 for x in allowed))
    prices = [1] * n if prices is None else prices
    require(len(prices) == n and all(type(x) is int and x > 0 for x in prices))
    require(n <= 6 or not include_fixed)

    @lru_cache(None)
    def common(states):
        v = allowed[states[0]]
        for k in states[1:]:
            v &= allowed[k]
        return (v & -v).bit_length() - 1 if v else None

    @lru_cache(None)
    def branch(states, i):
        return tuple(
            tuple(m for m in states if bool(m >> i & 1) == value)
            for value in (False, True)
        )

    @lru_cache(None)
    def tree(states, left, method):
        selected = common(states)
        if selected is not None:
            return 0, 0, selected
        require(left)
        if method == "best":
            options = left
        elif method == "first":
            options = left[:1]
        elif method == "size":
            options = (min(left, key=lambda i: (-importance[i], i)),)
        elif method == "flips":

            def flips(i):
                return sum(leaders[m] != leaders[m ^ 1 << i] for m in states)

            options = (min(left, key=lambda i: (-flips(i), i)),)
        else:
            raise ValueError("unknown tree")
        candidates = []
        for i in options:
            remaining = tuple(j for j in left if j != i)
            a, b = (tree(node, remaining, method) for node in branch(states, i))
            candidates.append(
                (
                    len(states) * prices[i] + a[0] + b[0],
                    prices[i] + max(a[1], b[1]),
                    [i, a[2], b[2]],
                )
            )
        return min(candidates, key=lambda x: (x[0], x[1], x[2][0]))

    full = tuple(range(1 << n))
    order = tuple(range(n))
    out = {m: tree(full, order, m) for m in ("best", "first", "size", "flips")}
    if include_fixed:
        # lexicographic permutations mean the first optimum wins ties
        out["fixed"] = min(
            (tree(full, p, "first") for p in permutations(order)), key=lambda t: t[:2]
        )
    return {k: dict(sum_cost=v[0], worst=v[1], tree=v[2]) for k, v in out.items()}


def follow(tree, state):
    path = []
    while isinstance(tree, list):
        i = tree[0]
        require(i not in path)
        path.append(i)
        tree = tree[1 + ((state >> i) & 1)]
    return tree, path


def lower_bound(allowed, state, n):
    """Smallest size of a fixing set chosen with privileged access to the state."""
    require(0 <= state < 1 << n and len(allowed) == 1 << n)
    for mask in sorted(range(1 << n), key=int.bit_count):
        v = allowed[state]
        for j, other in enumerate(allowed):
            if not (j ^ state) & mask:
                v &= other
        if v:
            return mask.bit_count()
    raise ValueError("no fixing set")
