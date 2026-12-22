"""Treat a reply as a bounded extra vote, never as independent proof."""

from collections import Counter


def decide(votes, reply, weight):
    counts = Counter(votes)
    if reply is not None and weight > 0:
        counts[reply] += weight
    peak = max(counts.values())
    if weight > 0 and reply is not None and counts[reply] == peak:
        return reply
    if counts[votes[0]] == peak:
        return votes[0]
    return min(k for k, v in counts.items() if v == peak)


def outcomes(votes, weight, labels):
    return sorted({decide(votes, k, weight) for k in (None, *labels)})


def active(rows, weight, labels):
    return [i for i, row in enumerate(rows) if len(outcomes(row, weight, labels)) > 1]


def schedule(rows, weight, labels, size, pack):
    """Plan before replies. Reordering defines a different full comparison."""
    relevant = active(rows, weight, labels)
    needed = set(relevant)
    order = list(range(len(rows)))
    if pack:
        order = relevant + [i for i in order if i not in needed]
    full = [order[j : j + size] for j in range(0, len(order), size)]
    return dict(
        active=relevant,
        full=full,
        keep=[j for j, b in enumerate(full) if needed.intersection(b)],
    )


def fit(rows, replies, truth, labels):
    baseline = [decide(v, None, 0) for v in rows]
    metrics = []
    for w in range(4):
        result = [decide(v, r, w) for v, r in zip(rows, replies, strict=True)]
        changes = Counter(
            (b == y, z == y) for b, z, y in zip(baseline, result, truth, strict=True)
        )
        metrics.append(
            dict(
                weight=w,
                correct=changes[True, True] + changes[False, True],
                gains=changes[False, True],
                lost=changes[True, False],
                possible=len(active(rows, w, labels)),
                changed=sum(a != b for a, b in zip(result, baseline, strict=True)),
            )
        )
    best = min(
        metrics, key=lambda m: (-m["correct"], m["lost"], m["possible"], m["weight"])
    )
    return dict(weight=best["weight"], scores=metrics)
