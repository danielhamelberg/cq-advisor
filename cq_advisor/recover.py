"""Distinguish reconstructible answers, costs and full observation traces.

Given a caller-verified binary table, a specified route stops at its first hit.
No provided or inferred answer is turned into a trusted observation.
"""

from fractions import Fraction
import re
from .plan import require

GOALS = ("answer", "winner", "trace", "cost")


def _int(v, a, b):
    return type(v) is int and a <= v <= b


def _validate(source, revision, prices, order, receipts, budget, goal, probabilities):
    require(
        type(source) is str
        and re.fullmatch(r"[a-z][a-z0-9_]{0,63}", source)
        and _int(revision, 1, 10**9),
        "invalid scope",
    )
    require(
        goal in GOALS and _int(budget, 0, 10**21), "invalid goal or remaining budget"
    )
    require(
        type(prices) is list
        and 1 <= len(prices) <= 64
        and all(_int(x, 1, 10**18) for x in prices),
        "supply one to 64 positive integer prices",
    )
    n = len(prices)
    require(
        type(order) is list
        and len(order) == n
        and all(_int(i, 0, n - 1) for i in order)
        and len(set(order)) == n,
        "invalid sensor order",
    )
    require(type(receipts) is list and len(receipts) <= n, "invalid prior receipts")
    known = {}
    for r in receipts:
        require(
            type(r) is dict
            and r.keys() == {"source", "revision", "sensor", "bit", "reference"}
            and r["source"] == source
            and type(r["revision"]) is int
            and r["revision"] == revision
            and _int(r["sensor"], 0, n - 1)
            and r["sensor"] not in known
            and type(r["bit"]) is bool
            and type(r["reference"]) is str
            and 0 < len(r["reference"]) <= 256
            and r["reference"].isprintable()
            and r["reference"].strip() == r["reference"],
            "invalid, duplicated or stale observation",
        )
        known[r["sensor"]] = r["bit"]
    require(
        probabilities is None
        or type(probabilities) is list
        and len(probabilities) == n
        and all(_int(p, 1, 999) for p in probabilities),
        "forecasts must be per mille, one to 999",
    )
    return known


def advise(source, revision, prices, order, receipts, budget, goal, probabilities=None):
    return _advise(
        source, revision, prices, order, receipts, budget, goal, probabilities
    )


def _advise(
    source,
    revision,
    prices,
    order,
    receipts,
    budget,
    goal,
    probabilities,
    *,
    legacy=False,
):
    known = _validate(
        source, revision, prices, order, receipts, budget, goal, probabilities
    )
    # Each possible hit ends at a different index. The last positive and a
    # completely negative run have the same route cost. No other prices tie.
    hits = []
    fees = set()
    spent = 0
    prefix = []
    certain = True
    for i in order:
        spent += prices[i]
        if i not in known or known[i]:
            hits.append(i)
            fees.add(spent)
        if i not in known:
            certain = False
        if certain:
            prefix.append([i, known[i]])
        if known.get(i) is True:
            break
    else:
        hits.append(None)
        fees.add(spent)
    answers = {i is not None for i in hits}
    unique = len(hits) == 1
    resolved = dict(
        answer=len(answers) == 1, winner=unique, trace=unique, cost=len(fees) == 1
    )
    result = dict(
        answer=next(iter(answers)) if resolved["answer"] else None,
        winner=hits[0] if unique else None,
        trace=prefix if unique else None,
        cost=min(fees) if resolved["cost"] else None,
    )
    # An all-false completion of the unknown prefix forces payment for every
    # relevant reading. An already known hit cuts off the remaining suffix.
    relevant = []
    if not resolved[goal]:
        for i in order:
            if known.get(i) is True:
                break
            if i not in known and (goal != "cost" or i != order[-1]):
                relevant.append(i)
    floor = sum(prices[i] for i in relevant)
    require((floor == 0) == resolved[goal], "inconsistent support calculation")
    expected = None
    # Each unknown before the first hit is necessary for tracing that hit.
    # An ID tie costs more on some completions even though the worst case ties.
    search = sorted(relevant) if (legacy or goal == "answer") else list(relevant)
    if probabilities is not None:
        # Winner, cost and trace require all earlier negatives. Query them
        # first. For any-hit, minimize expected spend by descending hit/fee.
        search = list(relevant)
        if goal == "answer":
            search.sort(key=lambda i: (-Fraction(probabilities[i], prices[i]), i))
        survive = Fraction(1)
        total = Fraction(0)
        for i in search:
            total += survive * prices[i]
            survive *= Fraction(1000 - probabilities[i], 1000)
        expected = str(total)
    mode = "inactive" if not floor else "unresolved" if floor > budget else "experiment"
    probe = search[0] if mode == "experiment" else None
    return dict(
        advisory_only=True,
        provisional=True,
        mode=mode,
        goal=goal,
        source=source,
        revision=revision,
        resolved=resolved,
        result=result,
        certain_prefix=prefix,
        possible_winners=hits,
        possible_costs=sorted(fees),
        min_new_cost=floor,
        expected_new_cost=expected,
        remaining=budget,
        probe=probe,
        charge=prices[probe] if probe is not None else 0,
        reason={
            "inactive": "goal_determined",
            "experiment": "guarantee_affordable",
            "unresolved": "cannot_guarantee",
        }[mode],
        limit="All missing binary combinations must be possible on one externally verified snapshot. Route costs include prior reads. New checks are separate. Optional probabilities assume independent hits. No reconstruction is a receipt.",
    )
