"""Allocate observations after forecasts and proposals have been frozen."""

from fractions import Fraction
from .engine import compile_job, require, same
from .measure import benefit


def conflict(rows, suggestion):
    rank = compile_job(rows)
    proposed = next((v for a, w, v in rows if a == suggestion), None)
    scores = []
    for j in range(len(rank[0][2])):
        gain, missing = benefit(rank, j)
        a = rank[0][2][j]
        b = proposed[j] if proposed is not None else None
        separates = a is not None and b is not None and not same(a, b)
        scores.append((int(separates), gain, -missing, -j))
    split, gain, minus, index = max(scores)
    return (
        bool(split),
        gain,
        -minus,
        -index,
        tuple(proposed) if proposed is not None else None,
    )


def orders(questions, forecasts, guesses, limit, prioritize=True):
    require(
        len(questions) == len(forecasts) == len(guesses)
        and 0 <= limit <= len(questions)
    )
    seen = {}
    bids = []
    for i, rows in enumerate(forecasts):
        if not rows:
            continue
        split, gain, missing, col, signature = conflict(rows, guesses[i])
        if signature is not None:
            seen.setdefault(signature, set()).add(questions[i])
        bids.append((i, col, gain, split, signature))
    queue = []
    for i, j, g, split, sig in bids:
        tier = 2 if prioritize and split and len(seen[sig]) > 1 else int(split)
        if g > Fraction(0) or split:
            queue.append((-tier, -g, i, j))
    return [(i, j) for _, _, i, j in sorted(queue)[:limit]]
