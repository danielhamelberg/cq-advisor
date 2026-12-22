"""Check both forecast-led and conservative proposals against the actual floors."""

from fractions import Fraction as Q
from .parts import Portfolio
from .risk import independent


def evaluate(plan, p):
    return sum(independent(c.costs, [p[i] for i in ids]) for ids, c in plan.parts)


def select(p, f, limit, *, legacy=False):
    primary = Portfolio(p, f, limit)
    alt = tuple(max(x, Q(1, 1000)) for x in f)
    candidates = {"nominal": primary}
    if limit > len(p) and any(f) and tuple(p) != alt:
        candidates["floors"] = Portfolio(alt, f, limit)
    if not legacy and len(p) >= 4 and limit > len(p) and any(f):
        candidates["mixed"] = Portfolio(p, f, limit, mixed=True)
    scores = {k: (v.bound, evaluate(v, p), v.depth) for k, v in candidates.items()}
    policy = min(scores, key=scores.get)
    winner = candidates[policy]
    x = winner.summary()
    x["expected"] = str(scores[policy][1])
    x["source"] = policy
    x["comparisons"] = {
        k: dict(upper=str(w), nominal=str(m), depth=h)
        for k, (w, m, h) in scores.items()
    }
    return winner, x
