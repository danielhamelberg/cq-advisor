"""Plan a short sequence of priced reviews when one report can copy another."""

from fractions import Fraction as F
from functools import lru_cache
from .plan import require

MOVES = ("keep", "inspect", "check")


def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi


def validate(values, price, inspection, accuracy, prior, hazard):
    require(
        type(values) is list
        and 1 <= len(values) <= 9
        and all(integer(v, 1, 10000) for v in values),
        "one to nine positive integer rewards required",
    )
    require(
        integer(price, 1, 10000) and integer(inspection, 1, 10000),
        "positive integer charges required",
    )
    require(
        integer(accuracy, 50, 99)
        and integer(prior, 0, 100)
        and integer(hazard, 0, 100),
        "invalid accuracy, prior or switching percentage",
    )


def calculate(
    values,
    price,
    inspection,
    accuracy,
    prior,
    hazard,
    *,
    history=(),
    mode="advisor",
    full=False,
):
    """Integrate over the latent source type. Verifying a label is a separate action.

    Computational benchmark modes are private to the development driver. The CLI
    only exposes the advisor and conditional next choices, never an audit result.
    """
    validate(values, price, inspection, accuracy, prior, hazard)
    require(
        mode in ("advisor", "myopic", "static", "no_change", "fixed", "check", "reset"),
        "invalid method",
    )
    require(
        type(history) in (list, tuple) and len(history) <= len(values),
        "invalid history",
    )
    start = F(prior, 100)
    shift = F(hazard, 100)
    p = F(accuracy, 100)
    discord = 2 * p * (1 - p)

    def advance(q):
        return q * (1 - shift) + (1 - q) * shift

    def observe(q, signal):
        if signal == "none":
            return q
        if signal == "disagree":
            require(q > 0, "disagreement impossible under current forecast")
            return F(1)
        return q * (1 - discord) / (1 - q * discord)

    def gain(i, q):
        # If both reports are independent, agreeing on a wrong answer has
        # probability (1-p)^2. Resolve disagreement by a perfect inspection.
        value = values[i]
        gross = value * p
        extra = q * (value * p * (1 - p) - inspection * discord)
        return dict(
            keep=gross - 1,
            inspect=F(value - inspection - 1),
            check=gross - 1 - price + extra,
        )

    def posterior(i, q, outcome):
        if mode == "static":
            return advance(q)
        if mode == "reset" and (i + 1) % 3 == 0:
            return start
        return advance(observe(q, outcome))

    def branches(i, q, action):
        if action != "check":
            return [("none", F(1), posterior(i, q, "none"))]
        out = [("agree", 1 - q * discord, posterior(i, q, "agree"))]
        if q:
            out.append(("disagree", q * discord, posterior(i, q, "disagree")))
        elif full:
            # Off-support keys are only required for a different law in stress
            # tests. A real user observation with zero likelihood raises above.
            out.append(("disagree", F(0), advance(F(1))))
        return out

    def best(scores):
        return max(MOVES, key=scores.get)

    @lru_cache(maxsize=None)
    def solve(i, q):
        if i == len(values):
            return F(0), None
        current = gain(i, q)
        next_plain = solve(i + 1, advance(q))[0]
        next_paid = sum(
            prob * solve(i + 1, new_q)[0]
            for _, prob, new_q in branches(i, q, "check")
            if prob
        )
        totals = {
            k: r + (next_paid if k == "check" else next_plain)
            for k, r in current.items()
        }
        chosen = best(totals)
        return totals[chosen], chosen

    def choice(i, q):
        if mode == "advisor":
            return solve(i, q)[1]
        if mode in ("myopic", "static", "reset"):
            return best(gain(i, q))
        return {"no_change": "keep", "fixed": "inspect", "check": "check"}[mode]

    def tree(i, q):
        if i == len(values):
            return None
        a = choice(i, q)
        return dict(
            choice=a, then={key: tree(i + 1, nxt) for key, _, nxt in branches(i, q, a)}
        )

    q = start
    used = set()
    paid = 0
    for event in history:
        require(
            type(event) is dict
            and event.keys() == {"choice", "signal", "source"}
            and event["choice"] in MOVES,
            "invalid past choice",
        )
        a = event["choice"]
        s = event["signal"]
        require(
            s in (("agree", "disagree") if a == "check" else ("none",)),
            "invalid returned signal",
        )
        ref = event["source"]
        require(
            type(ref) is str
            and ref.isprintable()
            and 0 < len(ref.strip()) <= 200
            and ref.casefold().strip() not in used,
            "distinct measurement receipts required",
        )
        used.add(ref.casefold().strip())
        paid += (
            1
            + price * (a == "check")
            + inspection * (a == "inspect" or s == "disagree")
        )
        q = advance(observe(q, s))
    i = len(history)
    try:
        if full:
            return tree(i, q)
        out = dict(
            advisory_only=True,
            spent=paid,
            remaining_jobs=len(values) - i,
            scope="Binary labels, known symmetric accuracy and copying dynamics, paid perfect inspection on disagreement. All prices are forecast points. No hard spend cap, no approval or execution.",
        )
        if i == len(values):
            return dict(out, mode="done", action=None)
        value, a = solve(i, q)
        current = gain(i, q)
        future = solve(i + 1, advance(q))[0]
        benefit = (
            sum(prob * solve(i + 1, nxt)[0] for _, prob, nxt in branches(i, q, "check"))
            - future
        )
        return dict(
            out,
            mode={"keep": "inactive", "check": "experiment", "inspect": "conditional"}[
                a
            ],
            action=a,
            myopic=best(current),
            independent_probability=float(q),
            expected_remaining_net=float(value),
            net_fraction=str(value),
            one_step_net={k: float(v) for k, v in current.items()},
            future_value_of_check=float(benefit),
            expected_check_charge=float(price + inspection * q * discord),
            maximum_check_charge=price + inspection,
            worst_remaining_charge=(len(values) - i) * (1 + price + inspection),
            continuations=[
                dict(
                    signal=k, probability=float(prob), next_action=solve(i + 1, nxt)[1]
                )
                for k, prob, nxt in branches(i, q, a)
            ],
        )
    finally:
        solve.cache_clear()


def review(values, price, inspection, accuracy, prior, hazard, history=()):
    return calculate(
        values, price, inspection, accuracy, prior, hazard, history=history
    )
