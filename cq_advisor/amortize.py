"""Choose when to pay for a reusable method over one bounded, unknown demand horizon."""

from fractions import Fraction
from .plan import require

LIMIT = 10**12


def bounded(value, low=0, high=LIMIT):
    return type(value) is int and low <= value <= high


def advise(
    direct, recurring, setup, low, high, overhead=0, cap=None, objective="regret"
):
    """Exact minimax on integer arrivals. All answers must be equivalent by external assessment.

    A scheduled switch pays the routing overhead on each arrival through purchase,
    never after it. Committing to direct service skips this overhead entirely.
    """
    require(
        all(bounded(x) for x in (direct, recurring, setup, overhead)),
        "invalid nonnegative price",
    )
    require(
        bounded(low, 1) and bounded(high, low),
        "expected a positive, ordered demand interval",
    )
    require(cap is None or bounded(cap, 0, 10**30), "invalid path cap")
    require(objective in ("regret", "ratio"), "expected regret or ratio")
    positive = direct > 0 and setup + overhead + recurring > 0
    require(
        positive or objective != "ratio",
        "ratio requires positive direct and immediate totals",
    )
    delta = direct - recurring
    fixed = setup + overhead
    base = dict(
        advisory_only=True,
        provisional=True,
        objective=objective,
        scope="Comparable verified outcomes, one unchanged workload, common units, fixed costs. Do not mix revisions or count past costs twice.",
        direct_at_high=high * direct,
        immediate_at_high=fixed + high * recurring,
        first_strict_saving=fixed // delta + 1 if delta > 0 else None,
    )
    if cap is not None and min(base["direct_at_high"], base["immediate_at_high"]) > cap:
        return dict(base, mode="unresolved", buy_at=None, reason="no_feasible_policy")

    def cost(n, k):
        if k is None:
            return n * direct
        if n < k:
            return n * (direct + overhead)
        return fixed + n * recurring + (k - 1) * (delta + overhead)

    # If direct is no dearer, no paid policy can improve on it.
    candidates = {None}
    if delta > 0:
        candidates.add(1)
        if objective == "ratio":
            last = high
            if cap is not None:
                last = min(
                    last, 1 + (cap - fixed - high * recurring) // (delta + overhead)
                )
            # The post-switch ratio peaks at arrival k for k>low. It
            # decreases until the offline cost curves cross (when setup >=
            # delta), and increases after that. The pre-switch peak is
            # nondecreasing and constant below the crossing. Test its two
            # neighbors and the latest affordable point. k<=low is dominated.
            crossing = fixed // delta
            for k in (crossing, crossing + 1, last):
                if low < k <= last:
                    candidates.add(k)

    choices = []
    for k in sorted(candidates, key=lambda x: x or 0):
        peak = cost(high, k)
        if cap is not None and peak > cap:
            continue
        points = {low, high}
        if k is not None and k > low:
            points.update((k - 1, k))
        gaps = {}
        ratios = {}
        for n in sorted(points):
            optimum = min(n * direct, fixed + n * recurring)
            fee = cost(n, k)
            gaps[n] = fee - optimum
            if positive:
                ratios[n] = Fraction(fee, optimum)
        regret = max(gaps.values())
        worst = max(ratios.values()) if positive else None
        values = gaps if objective == "regret" else ratios
        witness = max(values, key=values.get)
        report = dict(
            base,
            mode="inactive" if k is None else "prepare" if k == 1 else "wait",
            buy_at=k,
            regret=regret,
            ratio=str(worst) if positive else None,
            worst_cost=peak,
            witness_demand=witness,
            witness_cost=cost(witness, k),
            witness_best=min(witness * direct, fixed + witness * recurring),
        )
        choices.append((values[witness], k or 0, report))
    return min(choices, key=lambda x: x[:2])[2]
