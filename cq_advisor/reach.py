"""What can be established under this budget even with ideal probe selection?"""

from fractions import Fraction
from itertools import combinations
from .plan import advise, money, require, validate


def inspect(case, observations=(), *, depth=3, overhead=0, coverage="unspecified"):
    """Check all evidence subsets, independently of their expected value.

    A history leading to a decision is itself a feasible subset. Conversely the
    subset can be queried in its listed order. Each witness is conditional on
    that world, never a strategy guaranteed to work in all worlds.
    """
    validate(case, deterministic=True)
    base = advise(
        case,
        observations,
        depth=1,
        objective_mode="agreement",
        overhead=overhead,
        coverage=coverage,
    )
    require(
        coverage in ("unspecified", "challenged"),
        "no external verification in this helper",
    )
    require(
        type(depth) is int and 0 <= depth <= 4 and len(case["probes"]) <= 12,
        "up to four additional observations from at most twelve probes",
    )
    result = dict(
        advisory_only=True,
        mode="diagnostic",
        depth=depth,
        receipt_slots=base["receipt_slots"],
        effective_horizon=min(depth, base["receipt_slots"]),
        issues=base["issues"],
        scope="Conditional upper bound for each outcome separately. A common policy may achieve less. Fees include overhead. Risk is not charged to the hard budget.",
    )
    if base["issues"]:
        return dict(result, mode="review")
    used = {e["probe"] for e in observations if e.get("state") != "expired"}
    prices = {
        k: Fraction(money(test["cost"])) + Fraction(money(overhead))
        for k, test in case["probes"].items()
    }
    budget = Fraction(money(case["budget"])) - sum(
        prices[e["probe"]]
        for e in observations
        if e.get("state", "measured") in ("measured", "unavailable")
    )
    worlds = base["survivors"]
    decisions = case["decisions"]
    maxima = {w: max(r[w] for r in decisions.values()) for w in worlds}
    active = sorted(
        k
        for k, r in case["probes"].items()
        if r.get("eligible", True) and k not in used
    )
    bit = {w: 1 << i for i, w in enumerate(worlds)}
    supports = {
        k: sum(bit[w] for w in worlds if row[w] == maxima[w])
        for k, row in decisions.items()
    }
    ordering = sorted(
        (sum(prices[k] for k in subset), size, subset)
        for size in range(result["effective_horizon"] + 1)
        for subset in combinations(active, size)
    )
    weights = {w: Fraction(money(case["prior"][w])) for w in worlds}
    mass = sum(weights.values())
    answers = {k: {} for k in supports}
    for charge, _, subset in ordering:
        bins = {}
        for w in worlds:
            key = tuple(case["probes"][k]["predictions"][w] for k in subset)
            bins.setdefault(key, []).append(w)
        for group in bins.values():
            mask = sum(bit[w] for w in group)
            for k, eligible in supports.items():
                if mask & eligible == mask:
                    for w in group:
                        if w not in answers[k]:
                            answers[k][w] = dict(
                                fee=float(charge),
                                probes=subset,
                                affordable=charge <= budget,
                            )

    rows = {}
    for k, mask in supports.items():
        applicable = [w for w in worlds if mask & bit[w]]
        if not applicable:
            continue
        reachable = [w for w in applicable if answers[k].get(w, {}).get("affordable")]
        excluded = [w for w in applicable if w not in answers[k]]
        too_expensive = [
            w for w in applicable if w not in reachable and w not in excluded
        ]

        def weight(names):
            return sum(weights[w] for w in names)

        rows[k] = dict(
            applicable=applicable,
            conditional_mass=float(weight(applicable) / mass),
            reachable=reachable,
            within_class_ceiling=float(weight(reachable) / weight(applicable)),
            over_budget=too_expensive,
            no_separator_within_depth=excluded,
            least_fee_witnesses=answers[k],
        )
    return dict(
        result,
        remaining=float(budget),
        outcomes=rows,
        unreachable_classes=[k for k, r in rows.items() if not r["reachable"]],
    )
