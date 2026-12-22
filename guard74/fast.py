"""Choose only a tree. The allowance is derived separately from all realized paths."""

from small73.table import TABLE


def build(limit):
    lookup = {}
    for price, costs, tree in TABLE[3, limit]:
        lookup.setdefault(price, []).append((max(costs), costs, tree))
    return tuple(
        (offset * 100, a, b, c, options)
        for (offset, a, b, c), options in lookup.items()
    )


MENUS = {k: build(k) for k in (4, 5)}


def choice(pairs, which):
    (p, low_p), (q, low_q), (r, low_r) = pairs
    x, y, z = 100 - low_p, 100 - low_q, 100 - low_r
    best = 600
    tied = []
    for base, a, b, c, plans in MENUS[5 if which == "five" else 4]:
        cost = base + a * x + b * y + c * z
        if cost > best:
            continue
        if cost < best:
            best = cost
            tied.clear()
        tied.extend(plans)
    if best == 600:
        return next(tree for h, _, tree in tied if h == 3)
    if len(tied) == 1:
        return tied[0][2]
    u, v, w = 100 - p, 100 - q, 100 - r
    weights = (
        u * v * w,
        p * v * w,
        u * q * w,
        p * q * w,
        u * v * r,
        p * v * r,
        u * q * r,
        p * q * r,
    )
    return min(
        (
            sum(a * b for a, b in zip(weights, lengths, strict=True)),
            depth,
            lengths,
            tree,
        )
        for depth, lengths, tree in tied
    )[-1]
