"""Plan ahead when each branch must be optimal under conditional worst-case value."""

from fractions import Fraction
from .pool import UNIT, branch_menu, fraction, gain, masses


def evaluate_pair(items, yes, no, fee, positive, predicted):
    value = -fee * UNIT
    for j, (row, (lo, hi)) in enumerate(zip(items, predicted, strict=True)):
        if j in yes and j in no:
            value += gain(row, row["prob"] * 10_000, UNIT)
        elif j in yes:
            value += gain(row, lo, positive)
        elif j in no:
            value += gain(row, row["prob"] * 10_000 - hi, UNIT - positive)
    return fraction(value)


def consistent(items, slots, budget, assumption, original):
    # A branch is chosen after seeing the indication. Its denominator is fixed
    # by the marginal of the measured item, so compare joint numerators.
    initial = original["direct"]
    price = sum(items[i]["cost"] for i in initial)
    value = Fraction(*original["direct_value"])
    best = (
        -value,
        0,
        price * UNIT,
        len(initial),
        -1,
        initial,
        initial,
        price,
        price,
        None,
    )
    diagnostics = []
    for k, item in enumerate(items):
        test = item["check"]
        if test is None:
            continue
        fee = test["fee"]
        y, bounds = masses(items, k, assumption)
        if fee > budget or y in (0, UNIT):
            diagnostics.append(
                dict(probe=k, reason="budget" if fee > budget else "constant")
            )
            continue
        plans = list(branch_menu(items, slots, budget - fee))

        def choices(positive):
            mass = y if positive else UNIT - y
            each = [
                gain(row, lo if positive else row["prob"] * 10_000 - hi, mass)
                for row, (lo, hi) in zip(items, bounds, strict=True)
            ]
            scores = [(sum(each[i] for i in ids), ids, cost) for ids, cost, _ in plans]
            maximum = max(row[0] for row in scores)
            return [
                (list(ids), cost) for score, ids, cost in scores if score == maximum
            ]

        yes, no = choices(True), choices(False)

        def candidates():
            for a, c in yes:
                for b, d in no:
                    val = Fraction(*evaluate_pair(items, a, b, fee, y, bounds))
                    yield (
                        -val,
                        1,
                        fee * UNIT + y * c + (UNIT - y) * d,
                        len(a) + len(b),
                        k,
                        a,
                        b,
                        fee + c,
                        fee + d,
                        y,
                    )

        policy = min(candidates())
        delta = -policy[0] - value
        diagnostics.append(
            dict(
                probe=k,
                increment=[delta.numerator, delta.denominator],
                prob_yes=fraction(y),
                eligible_pairs=len(yes) * len(no),
            )
        )
        if policy < best:
            best = policy
    negative, paid, expected, _, k, a, b, c, d, prob = best
    val = -negative
    delta = val - value
    if val > Fraction(*original["value"]):
        raise ValueError("inconsistent bound")
    return dict(
        original,
        probe=k if paid else None,
        yes=a,
        no=b,
        value=[val.numerator, val.denominator],
        expected_expense=fraction(expected),
        price_yes=c,
        price_no=d,
        prob_yes=fraction(prob) if paid else None,
        improvement=[delta.numerator, delta.denominator],
        diagnostics=diagnostics,
    )
