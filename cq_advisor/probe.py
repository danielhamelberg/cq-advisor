"""Rank fresh, unit-cost probes for distinct observable failures."""

from collections import Counter
import hashlib
import json

if __package__ == "addon62":
    from addon60.consult import code, integer, shape, require
else:
    from .consult import code, integer, shape, require


def choose(pool, goals, observations):
    used = set()
    found = set()
    misses = Counter()
    for key, hits in observations:
        used.add(key)
        found.update(hits)
        for goal, risks in pool[key].items():
            if goal not in hits:
                misses.update((goal, risk) for risk in risks)
    if goals <= found:
        return None, 0
    best = None
    weight = -1
    for key, forecast in pool.items():
        if key in used:
            continue
        value = sum(
            1 << (len(used) - min(misses[goal, risk] for risk in risks))
            for goal, risks in forecast.items()
            if goal not in found
        )
        if value > weight:
            best, weight = key, value
    return best, max(0, weight)


def advise(d):
    shape(d, "version scope reviewed limit explore goals probes observations")
    require(integer(d["version"]) == 1)
    code(d["scope"])
    for k in ("reviewed", "explore"):
        require(type(d[k]) is bool)
    limit = integer(d["limit"], 0, 128)

    def labels(v, minimum=0):
        require(type(v) is list and minimum <= len(v) <= 256)
        result = {code(k) for k in v}
        require(len(result) == len(v))
        return result

    goals = labels(d["goals"], 1)
    pool = {}
    require(type(d["probes"]) is list and 1 <= len(d["probes"]) <= 4096)
    for p in d["probes"]:
        shape(p, "id forecasts")
        key = code(p["id"])
        f = p["forecasts"]
        require(key not in pool and type(f) is dict and f.keys() <= goals)
        pool[key] = {k: labels(v, 1) for k, v in f.items()}
    sig = hashlib.sha256(
        json.dumps(
            {k: v for k, v in d.items() if k != "observations"},
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    base = dict(contract=sig, authority=False, advisory_only=True, provisional=True)
    obs = d["observations"]
    require(type(obs) is list and len(obs) <= 128)
    seen = set()
    rows = []
    hits = set()
    for r in obs:
        shape(r, "contract id found")
        key = code(r["id"])
        evidence = labels(r["found"])
        require(key in pool and key not in seen and evidence <= goals)
        if r["contract"] != sig:
            return dict(base, mode="review", reason="contract_changed")
        rows.append((key, evidence))
        seen.add(key)
        hits.update(evidence)
    base.update(
        spent=len(seen), remaining=limit - len(seen), uncovered=sorted(goals - hits)
    )
    if not d["reviewed"] or len(rows) > limit:
        return dict(base, mode="review", reason="check_input_or_budget")
    if hits == goals:
        return dict(base, mode="stop", reason="all_exposed")
    if len(rows) == limit:
        return dict(base, mode="stop", reason="budget_spent")
    k, w = choose(pool, goals, rows)
    if k is None:
        return dict(base, mode="stop", reason="no_more_tests")
    if w == 0 and not d["explore"]:
        return dict(base, mode="inactive", reason="no_positive_forecast")
    return dict(
        base,
        mode="check",
        next_id=k,
        reason="explore" if w == 0 else "forecast",
        score_units=w,
        scale=1 << len(rows),
    )
