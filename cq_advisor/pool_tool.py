"""Review a conditional change plan without taking any action or trusting a supplied pin."""

from fractions import Fraction
from hashlib import sha256
import json
from .plan import require
from .reconsider import evaluate_pair, consistent
from .pool import UNIT, branch_menu, fraction, gain, masses, plan


def ratio(a, b):
    v = Fraction(a, b)
    return [v.numerator, v.denominator]


def certificate(contract, decision):
    raw = json.dumps(
        [1, contract, decision], sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return sha256(raw.encode()).hexdigest()


def branch(items, slots, capacity, selected, predicted, positive, yes):
    # Numerators keep the probability of reaching this branch. Condition only
    # after adding the rewards. The test fee is sunk for the local comparison.
    mass = positive if yes else UNIT - positive
    probabilities = []
    for row, (lo, hi) in zip(items, predicted, strict=True):
        marginal = row["prob"] * 10_000
        probabilities.append((lo, hi) if yes else (marginal - hi, marginal - lo))
    contribution = [
        gain(row, lo, mass) for row, (lo, _) in zip(items, probabilities, strict=True)
    ]
    incumbent = sum(contribution[j] for j in selected)
    neg, fee, n, ids = min(
        (-sum(contribution[j] for j in ids), price, len(ids), ids)
        for ids, price, _ in branch_menu(items, slots, capacity)
    )
    # Keep the agreed action on a tie. Choosing the cheapest tied alternative
    # on each path independently can reduce the joint guarantee.
    tie = -neg == incumbent and list(ids) != selected
    if tie:
        ids, fee = selected, sum(items[j]["cost"] for j in selected)
    return dict(
        probability=fraction(mass),
        posterior=[
            dict(low=ratio(lo, mass), high=ratio(hi, mass)) for lo, hi in probabilities
        ],
        original=selected,
        change_price=sum(items[j]["cost"] for j in selected),
        conditional_floor=ratio(incumbent, mass),
        conditional_best=list(ids),
        conditional_best_price=fee,
        conditional_best_floor=ratio(-neg, mass),
        strict_disagreement=-neg > incumbent,
        differences_on_tie=tie,
    )


def explore(
    items, slots, budget, assumption="unknown", observation=None, policy="reassess"
):
    require(policy in ("reassess", "commit"), "choose reassess or commit")
    original = plan(items, slots, budget, assumption)
    decision = (
        consistent(items, slots, budget, assumption, original)
        if policy == "reassess"
        else dict(original)
    )
    decision.update(
        policy=policy,
        prior_best_value=original["value"],
        prior_best_probe=original["probe"],
    )
    k = decision["probe"]
    if k is None:
        require(observation is None, "no reading was proposed")
        return dict(
            decision,
            mode="propose" if decision["direct"] else "inactive",
            action=decision["direct"],
            pin=None,
        )
    fee = items[k]["check"]["fee"]
    y, bounds = masses(items, k, assumption)
    branches = {
        key: branch(items, slots, budget - fee, decision[key], bounds, y, key == "yes")
        for key in ("yes", "no")
    }
    check = evaluate_pair(items, decision["yes"], decision["no"], fee, y, bounds)
    require(check == decision["value"], "inconsistent plan value")
    revised = evaluate_pair(
        items,
        branches["yes"]["conditional_best"],
        branches["no"]["conditional_best"],
        fee,
        y,
        bounds,
    )
    require(
        Fraction(*revised) <= Fraction(*check), "inconsistent contingent alternative"
    )
    contract = dict(
        items=items, slots=slots, budget=budget, assumption=assumption, policy=policy
    )
    pin = certificate(contract, decision)
    out = dict(
        decision,
        mode="experiment",
        action=None,
        pin=pin,
        price=fee,
        branches=branches,
        replanned_value=revised,
        commitment_matters=any(v["strict_disagreement"] for v in branches.values()),
    )
    if observation is None:
        return out
    require(
        type(observation) is dict
        and set(observation) == {"pin", "probe", "source", "value"}
        and observation["pin"] == pin
        and type(observation["probe"]) is int
        and observation["probe"] == k
        and type(observation["source"]) is str
        and observation["source"].isprintable()
        and observation["source"] == observation["source"].strip()
        and 1 <= len(observation["source"]) <= 256
        and type(observation["value"]) is int
        and observation["value"] in (0, 1),
        "require matching pin, probe index, source reference and integer reading",
    )
    event = "yes" if observation["value"] else "no"
    current = branches[event]
    if current["strict_disagreement"]:
        mode, action = "review", None
    else:
        action = current["original"]
        mode = "propose" if action else "inactive"
    return dict(
        out,
        mode=mode,
        action=action,
        observed=event,
        source=observation["source"],
        spent=fee,
        remaining=budget - fee,
        current=current,
    )
