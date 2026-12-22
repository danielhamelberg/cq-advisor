"""Exact one-step value for a finite distribution over complete matchings."""

from functools import lru_cache
from .engine import require, solve


def restrict(weights, confirmed):
    n = len(weights)
    pins = dict(confirmed)
    require(1 <= n <= 10 and len(pins) == len(confirmed) == len(set(pins.values())))
    require(
        all(
            type(i) is int and 0 <= i < n and type(j) is int and j in weights[i]
            for i, j in pins.items()
        )
    )
    used = set(pins.values())
    result = []
    for i, opts in enumerate(weights):
        require(
            type(opts) is dict
            and all(
                type(j) is int and 0 <= j < n and type(w) is int and w > 0
                for j, w in opts.items()
            )
        )
        result.append(
            {
                j: w
                for j, w in opts.items()
                if (j == pins[i] if i in pins else j not in used)
            }
        )
    return result


def distribution(weights):
    """Return the normalizer and total mass for each link in any complete assignment."""
    n = len(weights)

    @lru_cache(None)
    def suffix(mask):
        i = mask.bit_count()
        if i == n:
            return 1
        return sum(
            w * suffix(mask | 1 << j)
            for j, w in weights[i].items()
            if not (mask >> j) & 1
        )

    mass = suffix(0)
    require(mass > 0)
    prefix = {0: 1}
    marginals = []
    for opts in weights:
        row = {}
        nxt = {}
        for mask, before in prefix.items():
            for j, w in opts.items():
                if mask >> j & 1:
                    continue
                after = mask | 1 << j
                tail = suffix(after)
                if tail:
                    m = before * w
                    nxt[after] = nxt.get(after, 0) + m
                    row[j] = row.get(j, 0) + m * tail
        require(sum(row.values()) == mass)
        marginals.append(row)
        prefix = nxt
    require(prefix == {(1 << n) - 1: mass})
    return mass, marginals


def decide(weights, values, confirmed=()):
    require(
        len(weights) == len(values) and all(type(v) is int and v > 0 for v in values)
    )
    effective = restrict(weights, confirmed)
    total, marginals = distribution(effective)
    utility, plan = solve(
        [
            {j: values[i] * count for j, count in r.items()}
            for i, r in enumerate(marginals)
        ]
    )
    return dict(total=total, marginals=marginals, utility=utility, plan=plan)


def evaluate(weights, values, confirmed=(), allowed=None):
    """One exact return per offered query. No privileged access to which return is true."""
    base = decide(weights, values, confirmed)
    options = {}
    for i, row in enumerate(base["marginals"]):
        if len(row) < 2 or allowed is not None and i not in allowed:
            continue
        branches = {}
        for j, mass in sorted(row.items()):
            result = decide(weights, values, [*confirmed, (i, j)])
            require(mass == result["total"] and result["plan"][i] == j)
            branches[j] = {k: result[k] for k in ("total", "utility", "plan")}
        gain = sum(r["utility"] for r in branches.values()) - base["utility"]
        # A forced repair can exclude the earlier plan. Its expected change can be negative.
        options[i] = dict(gain=gain, branches=branches)
    return dict(base, options=options)
