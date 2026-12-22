"""Certify a four-weight calibration winner from partial, indivisible replies."""

from fractions import Fraction
from itertools import combinations
from .engine import decide, outcomes

PAIRS = tuple(combinations(range(4), 2))


def compile_archive(groups, labels):
    scale = 1 + sum(len(group["rows"]) for group in groups)
    potential = [0] * 4
    catalog = {}
    for group in groups:
        rows = []
        widths = [0] * len(PAIRS)
        for row in group["rows"]:
            v, y = row["votes"], row["label"]
            base = decide(v, None, 0)
            for w in range(4):
                potential[w] += int(len(outcomes(v, w, labels)) > 1)
            effects = {}
            for r in (None, *labels):
                choices = [decide(v, r, w) for w in range(4)]
                scores = [
                    scale * int(a == y) - int(base == y and a != y) for a in choices
                ]
                effects[r] = tuple(scores[j] - scores[k] for j, k in PAIRS)
            # Missing and echoing the local result have identical consequences.
            if effects[None] != effects[base]:
                raise ValueError("unsupported failure semantics")
            limits = [(min(q), max(q)) for q in zip(*effects.values(), strict=True)]
            for j, (lo, hi) in enumerate(limits):
                widths[j] += hi - lo
            rows.append((effects, limits))
        catalog[group["id"]] = (rows, widths, group["fee"])
    return catalog, [(v, w) for w, v in enumerate(potential)]


def budget_exclusions(offers, catalog, relevant, bounds, live, priority, remaining):
    """Rule out openings that cannot establish any winner within the cap."""
    # A paid group can improve a pair's worst margin by at most its width.
    # Relax all further purchases to fractional ones and let every comparison
    # choose its own most favorable replies. Even this optimistic bound must
    # cover every rival for at least one potential winner.
    orders = {
        i: sorted(
            offers,
            key=lambda k: Fraction(catalog[k][1][i], catalog[k][2]),
            reverse=True,
        )
        for i in relevant
    }
    excluded = []
    for first in offers:
        _, widths, price = catalog[first]
        left = remaining - price
        possible = set(live)
        for i, order in orders.items():
            j, k = PAIRS[i]
            lo, hi = bounds[i]
            lift = widths[i]
            balance = left
            for key in order:
                if not balance:
                    break
                _, extra, fee = catalog[key]
                if key == first or fee > left:
                    continue
                take = min(balance, fee)
                # Floor the fractional tail because actual margins are integers.
                lift += extra[i] * take // fee
                balance -= take
            if lo + lift < int(priority[j] > priority[k]):
                possible.discard(j)
            if lift - hi < int(priority[k] > priority[j]):
                possible.discard(k)
            if not possible:
                excluded.append(first)
                break
    return excluded


def inspect(archive, replies, remaining):
    catalog, priority = archive
    bounds = [[0, 0] for _ in PAIRS]
    for key, (rows, _, _) in catalog.items():
        for i, (effects, limits) in enumerate(rows):
            if key in replies:
                realized = effects[replies[key][i]]
                for b, x in zip(bounds, realized, strict=True):
                    b[0] += x
                    b[1] += x
            else:
                for b, (lo, hi) in zip(bounds, limits, strict=True):
                    b[0] += lo
                    b[1] += hi
    beaten = set()
    wins = [0] * 4
    for (j, k), (lo, hi) in zip(PAIRS, bounds, strict=True):
        if lo > 0 or lo == 0 and priority[j] < priority[k]:
            beaten.add(k)
            wins[j] += 1
        elif hi < 0 or hi == 0 and priority[k] < priority[j]:
            beaten.add(j)
            wins[k] += 1
    winner = wins.index(3) if 3 in wins else None
    live = [j for j in range(4) if j not in beaten]
    relevant = [i for i, (j, k) in enumerate(PAIRS) if j in live and k in live]
    offers = {}
    for key, (_, widths, fee) in catalog.items():
        if key not in replies and fee <= remaining:
            benefit = sum(widths[i] for i in relevant)
            if benefit:
                offers[key] = Fraction(benefit, fee)
    result = dict(weight=winner, undefeated=live, bounds=bounds, next_id=None)
    if offers and winner is None:
        excluded = budget_exclusions(
            offers, catalog, relevant, bounds, live, priority, remaining
        )
        if excluded:
            result["budget_excluded"] = excluded
            for k in excluded:
                del offers[k]
        if offers:
            result["next_id"] = max(offers, key=offers.get)
    return result
