"""Plan for a stated downstream refusal rule without granting action authority."""

from fractions import Fraction
from functools import lru_cache
from math import log2
from .plan import advise, number, partition, require, validate


def rational(x):
    return Fraction(str(x))


def compare(
    case, *, threshold, floor=0, depth=2, observations=(), coverage="unspecified"
):
    """Maximize expected terminal payoff under one host rule, paying for every branch.

    The threshold is minimum mass on which an action is optimal, not its utility.
    Forecasts are counterfactual. Only a common optimum may enter 'decision'.
    """
    require(
        number(threshold) and number(floor), "expected threshold and floor in [0,1]"
    )
    require(type(depth) is int and depth in (1, 2), "depth must be one or two")
    require(coverage in ("unspecified", "challenged"), "unexpected coverage")
    # Keep one evidence interpreter. Ignore its forced-action ranking.
    validate(case, deterministic=True)
    checked = advise(case, observations, depth=1, coverage=coverage)
    report = {
        k: checked[k]
        for k in (
            "advisory_only",
            "objective",
            "metric",
            "target",
            "coverage",
            "history",
            "survivors",
            "spent",
            "remaining",
            "issues",
            "receipt_slots",
        )
    }
    report.update(
        threshold=threshold,
        floor=floor,
        horizon=depth,
        effective_horizon=min(depth, checked["receipt_slots"]),
        mode="review",
        decision=None,
        probe=None,
        value=None,
        stop_value=None,
        forecast_action=None,
        scope="Host behavior forecast under supplied weights. Only a common optimum supports a decision.",
    )
    if report["issues"]:
        return report
    require(
        len(case["probes"]) <= 16 or depth == 1,
        "two-step comparisons allow at most 16 probes",
    )
    probes = case["probes"]
    prior = {w: rational(p) for w, p in case["prior"].items()}
    utility = {
        k: {w: rational(u) for w, u in row.items()}
        for k, row in case["decisions"].items()
    }
    maxima = {w: max(r[w] for r in utility.values()) for w in prior}
    threshold_q, floor_q = rational(threshold), rational(floor)
    costs = {k: rational(r["cost"]) for k, r in probes.items()}
    risk = {k: rational(r.get("risk", 0)) for k, r in probes.items()}
    used = {r["probe"] for r in observations if r.get("state") != "expired"}
    budget = rational(case["budget"]) - sum(
        costs[r["probe"]]
        for r in observations
        if r.get("state", "measured") in ("measured", "unavailable")
    )
    active = tuple(
        sorted(
            k for k, r in probes.items() if k not in used and r.get("eligible", True)
        )
    )

    @lru_cache(maxsize=8192)
    def terminal(worlds):
        total = sum(prior[w] for w in worlds)
        best, choice, support = floor_q, None, None
        for k in sorted(utility):
            row = utility[k]
            mass = sum(prior[w] for w in worlds if row[w] == maxima[w])
            if mass < threshold_q * total:
                continue
            value = sum(row[w] * prior[w] for w in worlds) / total
            if value > best:
                best, choice, support = value, k, mass / total
        return best, choice, support, total

    def search(worlds, funds, available, left, details=False):
        stop, _, _, total = terminal(worlds)
        if not left:
            return stop, None, []
        rows = []
        for k in available:
            if costs[k] > funds:
                continue
            parts = partition(worlds, probes[k])
            if len(parts) == 1:
                continue
            gross = Fraction(0)
            entropy = 0
            outcomes = {}
            for reading, group in parts.items():
                group = tuple(group)
                immediate, action, _, mass = terminal(group)
                p = mass / total
                best, then = immediate, None
                if left > 1 and len(group) > 1:
                    best, then, _ = search(
                        group,
                        funds - costs[k],
                        tuple(a for a in available if a != k),
                        left - 1,
                    )
                gross += p * best
                entropy -= float(p) * log2(float(p))
                if details:
                    outcomes[reading] = dict(
                        probability=float(p),
                        survivors=group,
                        forecast_if_stop=action,
                        follow_up=then,
                    )
            net = gross - costs[k] - risk[k]
            rows.append(
                (
                    (
                        -net,
                        risk[k],
                        -probes[k].get("reversibility", 1),
                        costs[k],
                        -round(entropy, 12),
                        k,
                    ),
                    dict(
                        probe=k,
                        net_value=float(net),
                        margin=float(net - stop),
                        cost=float(costs[k]),
                        risk=float(risk[k]),
                        information_bits=entropy,
                        outcomes=outcomes,
                    ),
                )
            )
        rows.sort(key=lambda r: r[0])
        ranking = [r for _, r in rows] if details else []
        if rows and -rows[0][0][0] > stop:
            return -rows[0][0][0], rows[0][1]["probe"], ranking
        return stop, None, ranking

    start = tuple(checked["survivors"])
    stop, choice, support, _ = terminal(start)
    value, key, ranking = search(start, budget, active, report["effective_horizon"], True)
    decision = choice if key is None and support == 1 else None
    report.update(
        mode="experiment" if key else "decide" if decision else "unresolved",
        decision=decision,
        probe=key,
        value=float(value),
        stop_value=float(stop),
        forecast_action=choice,
        forecast_support=None if support is None else float(support),
        ranking=ranking,
    )
    if not report["receipt_slots"] and decision is None:
        report["reason"] = "history_full"
    return report
