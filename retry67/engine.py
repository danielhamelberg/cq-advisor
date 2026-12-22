"""Exact two-try policy over externally reviewed deterministic forecasts."""

from collections import Counter, defaultdict
from fractions import Fraction
import re


def require(test):
    if not test:
        raise ValueError("invalid input")


def amount(x):
    return type(x) is int and 0 <= x <= 1000000


def tag(x):
    return type(x) is str and re.fullmatch(r"[a-zA-Z0-9._-]{1,60}", x)


def fields(x, keys):
    require(type(x) is dict and set(x) == set(keys.split()))


def validate(d):
    fields(
        d,
        "version objective scope options fees reward limit slots worlds current reviewed history",
    )
    require(type(d["version"]) is int and d["version"] == 1 and tag(d["scope"]))
    require(
        type(d["objective"]) is str
        and 0 < len(d["objective"]) <= 180
        and d["objective"].isprintable()
        and d["objective"].strip()
    )
    require(type(d["current"]) is bool and type(d["reviewed"]) is bool)
    keys = d["options"]
    require(
        type(keys) is list
        and 1 <= len(keys) <= 24
        and all(map(tag, keys))
        and len(set(keys)) == len(keys)
    )
    require(
        type(d["fees"]) is list
        and len(keys) == len(d["fees"])
        and all(map(amount, d["fees"]))
    )
    require(
        amount(d["limit"])
        and amount(d["reward"])
        and d["reward"] > 0
        and amount(d["slots"])
        and d["slots"] in (1, 2)
    )
    require(type(d["worlds"]) is list and 1 <= len(d["worlds"]) <= 256)
    known = Counter()
    for w in d["worlds"]:
        fields(w, "answer mass feedback")
        require(w["answer"] in keys and amount(w["mass"]) and w["mass"] > 0)
        f = w["feedback"]
        require(type(f) is list and len(f) == len(keys))
        j = keys.index(w["answer"])
        require(all((z is None) if i == j else tag(z) for i, z in enumerate(f)))
        known[j, tuple(f)] += w["mass"]
    require(type(d["history"]) is list and len(d["history"]) <= 2)
    for r in d["history"]:
        fields(r, "scope action fee result")
        require(tag(r["scope"]) and tag(r["action"]) and amount(r["fee"]))
        value = r["result"]
        require(tag(value) or value in ("@success", "@expired", "@withdrawn"))
    return [(i, f, w) for (i, f), w in sorted(known.items())]


def rank(worlds, actions, fees, reward, limit, slots):
    mass = sum(w for _, _, w in worlds)
    require(mass and slots in (1, 2))
    options = []
    for i in actions:
        if fees[i] > limit:
            continue
        buckets = defaultdict(Counter)
        hit = 0
        for y, forecast, w in worlds:
            if i == y:
                hit += w
            else:
                buckets[forecast[i]][y] += w
        # A diagnostic option can be worth trying even if it cannot be the answer.
        spend = mass * fees[i]
        answers = {}
        first_hit = hit
        for bit, counts in sorted(buckets.items()):
            w = sum(counts.values())
            candidates = [
                (v * reward - w * fees[j], -fees[j], -j)
                for j, v in counts.items()
                if slots == 2 and j in actions and fees[i] + fees[j] <= limit
            ]
            alternative = max(candidates, default=(0, 0, 0))
            j = -alternative[2] if alternative[0] > 0 else None
            if j is not None:
                hit += counts[j]
                spend += w * fees[j]
            answers[bit] = (j, w)
        options.append(
            dict(
                index=i,
                net=reward * hit - spend,
                cost=spend,
                success=hit,
                immediate=first_hit,
                branches=answers,
            )
        )
    options.sort(key=lambda r: (-r["net"], r["cost"], r["index"]))
    return options, mass


def advise(d):
    worlds = validate(d)
    fees = d["fees"]
    keys = d["options"]
    past = d["history"]
    spent = sum(r["fee"] for r in past)
    remaining = d["limit"] - spent
    left = d["slots"] - len(past)
    info = dict(
        scope=d["scope"],
        objective=d["objective"],
        provisional=True,
        authority=False,
        spent=spent,
        remaining=remaining,
        attempts_left=left,
    )

    def hold(reason):
        return dict(info, status="hold", reason=reason)

    if not d["reviewed"] or not d["current"]:
        return hold("review")
    if min(left, remaining) < 0:
        return hold("over_budget")
    actions = list(range(len(keys)))
    for n, r in enumerate(past):
        if r["scope"] != d["scope"] or r["action"] not in keys:
            return hold("scope")
        i = keys.index(r["action"])
        if fees[i] != r["fee"] or i not in actions:
            return hold("charge_or_repeat")
        actions.remove(i)
        value = r["result"]
        if value == "@withdrawn":
            return hold("withdrawn")
        if value == "@success":
            if n + 1 != len(past) or all(k != i for k, f, w in worlds):
                return hold("conflict")
            return dict(info, status="stop", reason="reported_success")
        worlds = [
            (k, f, w)
            for k, f, w in worlds
            if k != i and (value == "@expired" or value == f[i])
        ]
        if not worlds:
            return hold("conflict")
    if not left:
        return hold("exhausted")
    proposals, mass = rank(worlds, actions, fees, d["reward"], remaining, left)
    if not proposals or proposals[0]["net"] <= 0:
        return hold("no_positive_affordable_attempt")

    def fraction(n):
        return str(Fraction(n, mass))

    def row(option):
        return dict(
            action=keys[option["index"]],
            first_hit=fraction(option["immediate"]),
            overall_hit=fraction(option["success"]),
            expected_fee=fraction(option["cost"]),
            net=fraction(option["net"]),
        )

    best = proposals[0]
    return dict(
        info,
        status="suggest",
        fee=fees[best["index"]],
        **row(best),
        branches={
            bit: dict(mass_fraction=fraction(w), next=None if j is None else keys[j])
            for bit, (j, w) in best["branches"].items()
        },
        alternatives=[row(p) for p in proposals[1:]],
        viable_forecasts=len(worlds),
    )
