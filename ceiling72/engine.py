"""Minimize the largest missed gain before paying for another selection method."""


def best(scores, limit):
    return sorted(
        sorted((i for i, v in enumerate(scores) if v > 0), key=lambda i: -scores[i])[
            :limit
        ]
    )


def measure(intervals, limit, chosen):
    """For the fixed plan put its actions at their lower endpoint and others high."""
    active = set(chosen)
    values = [lo if i in active else hi for i, (lo, hi) in enumerate(intervals)]
    rival = best(values, limit)
    loss = sum(values[i] for i in rival) - sum(values[i] for i in chosen)
    return dict(plan=chosen, ceiling=loss, rival=rival, witness=values)


def solve(intervals, limit):
    """Exact minimax regret for independent intervals and unit capacity per choice."""
    # The largest up-to-limit positive entries sum to the minimum over t >= 0
    # of limit*t + sum(max(0, v_i-t)). A breakpoint is always sufficient.
    thresholds = {0} | {x for row in intervals for x in row if x > 0}

    def at(t):
        savings = [lo + max(0, hi - t) - max(0, lo - t) for lo, hi in intervals]
        chosen = best(savings, limit)
        cost = (
            limit * t
            + sum(max(0, hi - t) for lo, hi in intervals)
            - sum(savings[i] for i in chosen)
        )
        return cost, len(chosen), chosen, t

    score, _, selected, threshold = min(map(at, thresholds))
    out = measure(intervals, limit, selected)
    if out["ceiling"] != score:
        raise ArithmeticError("interval mismatch")
    return dict(out, threshold=threshold)
