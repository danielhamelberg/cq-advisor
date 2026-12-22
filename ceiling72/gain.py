"""Check attainable policies using a signed gain measured on labeled history."""

from .engine import best, solve


def route(counts, denominator, gain, limit, price):
    if not denominator:
        return []
    return best([gain * n - price * denominator for n in counts], limit)


def regions(counts, denominator, low, high, limit, price):
    # All actions have the same call price. Once the rate is positive,
    # their relative order is fixed. Include the first profitable integer.
    points = {low, high + 1}
    if denominator:
        for n in counts:
            if n > 0:
                x = price * denominator // n + 1
                if low < x <= high:
                    points.add(x)
    edges = sorted(points)
    out = []
    for a, b in zip(edges, edges[1:]):
        plan = route(counts, denominator, a, limit, price)
        if out and out[-1]["plan"] == plan:
            out[-1]["high"] = b - 1
        else:
            out.append(dict(low=a, high=b - 1, plan=plan))
    return out


def difference(intervals, default, plan):
    a = set(default)
    b = set(plan)
    return sum(intervals[i][1] for i in b - a) - sum(intervals[i][0] for i in a - b)


def decide(counts, denominator, training, observed, limit, protected, price=1):
    """Intervals have unit step and every historical batch has a unit fee."""
    if any(
        not a <= observed[i] <= b for i, (a, b) in enumerate(training) if i in observed
    ):
        raise ValueError("outside historical bounds")
    intervals = [(-price if protected else -n - price, n - price) for n in counts]
    base = solve(intervals, limit)
    low = sum(observed.get(i, a) for i, (a, b) in enumerate(training))
    high = sum(observed.get(i, b) for i, (a, b) in enumerate(training))
    widths = [b - a for a, b in training]
    open_ids = sorted(
        (i for i, w in enumerate(widths) if i not in observed and w),
        key=lambda i: -widths[i],
    )
    remaining = [high - low]
    for i in open_ids:
        remaining.append(remaining[-1] - widths[i])
    plans = regions(counts, denominator, low, high, limit, price)
    for r in plans:
        span = r["high"] - r["low"]
        # Observing total width w permits every remaining interval of width
        # high-low-w wholly within [low, high]. Only the span is needed.
        r["fewest"] = next(j for j, w in enumerate(remaining) if w <= span)
        r["gross"] = difference(intervals, base["plan"], r["plan"])
        r["net"] = r["gross"] - r["fewest"]
    fixed = len(plans) == 1
    return dict(
        base=base,
        low=low,
        high=high,
        regions=plans,
        bound=max(r["net"] for r in plans),
        next_index=None if fixed else open_ids[0],
        fixed=plans[0]["plan"] if fixed else None,
    )
