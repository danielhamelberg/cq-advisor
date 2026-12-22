"""Numerical measurement queue. One independent job per purchase, or shared batches."""

from fractions import Fraction
from hashlib import sha256
import json
import re
from .engine import compile_job, require, same, amount


def tag(s):
    return type(s) is str and bool(re.fullmatch(r"[a-zA-Z0-9._-]{1,60}", s))


def number(n):
    return type(n) is int and 0 <= n <= 1000000


def fields(obj, s):
    require(type(obj) is dict and set(obj) == set(s.split()))


def validate(d):
    fields(
        d,
        "version objective scope mode jobs probes benefit fee limit reviewed current history",
    )
    require(type(d["version"]) is int and d["version"] == 1)
    require(
        type(d["objective"]) is str
        and d["objective"].isprintable()
        and d["objective"].strip()
        and len(d["objective"]) <= 180
    )
    require(d["mode"] in ("separate", "batch") and tag(d["scope"]))
    require(type(d["reviewed"]) is bool and type(d["current"]) is bool)
    require(
        number(d["limit"])
        and d["limit"] <= 128
        and number(d["benefit"])
        and d["benefit"] > 0
        and number(d["fee"])
    )
    probes = d["probes"]
    require(
        type(probes) is list
        and 1 <= len(probes) <= 32
        and all(map(tag, probes))
        and len(probes) == len(set(probes))
    )
    require(type(d["jobs"]) is list and 1 <= len(d["jobs"]) <= 64)
    jobs = {}
    for job in d["jobs"]:
        fields(job, "id forecasts")
        name = job["id"]
        require(tag(name) and name not in jobs)
        items = job["forecasts"]
        require(type(items) is list and 1 <= len(items) <= 128)
        rows = []
        for r in items:
            fields(r, "option weight readings")
            require(
                tag(r["option"])
                and type(r["readings"]) is list
                and len(r["readings"]) == len(probes)
            )
            rows.append((r["option"], r["weight"], r["readings"]))
        compile_job(rows)
        jobs[name] = rows
    require(sum(map(len, jobs.values())) * len(probes) <= 48000)
    require(type(d["history"]) is list and len(d["history"]) <= 128)
    for r in d["history"]:
        fields(r, "contract job probe state readings fee")
        require(type(r["contract"]) is str and number(r["fee"]))
        require(r["state"] in ("observed", "expired", "withdrawn"))
        require(tag(r["probe"]) and (r["job"] is None or tag(r["job"])))
        require(
            type(r["readings"]) is dict
            and all(
                tag(k) and (y is None or amount(y)) for k, y in r["readings"].items()
            )
        )
    fixed = {k: v for k, v in d.items() if k not in ("history", "current", "reviewed")}
    serial = json.dumps(
        fixed, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()
    return jobs, sha256(serial).hexdigest()


def benefit(unique, j):
    rescued = missing = 0
    mass = sum(w for w, k, p in unique)
    for i, (w, k, p) in enumerate(unique):
        if p[j] is None:
            missing += w
        elif i and all(not same(q[j], p[j]) for _, _, q in unique[:i]):
            rescued += w
    return Fraction(rescued, mass), Fraction(missing, mass)


def advise(d):
    jobs, digest = validate(d)
    probes = d["probes"]
    history = d["history"]
    batch = d["mode"] == "batch"
    spent = sum(r["fee"] for r in history)
    cost = d["fee"]
    info = dict(
        authority=False,
        advisory_only=True,
        provisional=True,
        scope=d["scope"],
        contract=digest,
        objective=d["objective"],
        attempts=len(history),
        spent=spent,
        remaining=d["limit"] - len(history),
    )

    def stop(mode, reason):
        return dict(info, mode=mode, reason=reason)

    if not d["current"] or not d["reviewed"]:
        return stop("review", "unreviewed")
    if len(history) > d["limit"]:
        return stop("review", "over_budget")
    used = set()
    for r in history:
        name = r["job"]
        if r["contract"] != digest or r["fee"] != cost or r["probe"] not in probes:
            return stop("review", "contract_or_fee")
        if (batch and name is not None) or (not batch and name not in jobs):
            return stop("review", "scope")
        unit = r["probe"] if batch else name
        if unit in used:
            return stop("review", "repeat")
        used.add(unit)
        expected = set(jobs) if batch else {name}
        if set(r["readings"]) != expected:
            return stop("review", "incomplete")
        if r["state"] == "withdrawn":
            return stop("review", "withdrawn")
        if r["state"] == "expired":
            continue
        j = probes.index(r["probe"])
        for k, y in r["readings"].items():
            if y is None:
                continue
            jobs[k] = [(a, w, p) for a, w, p in jobs[k] if same(p[j], y)]
            if not jobs[k]:
                return stop("review", "outside_forecast")
    candidates = {k: compile_job(v) for k, v in jobs.items()}
    info["open_jobs"] = [
        dict(
            job=k,
            options=[a for a, _, _ in jobs[k]],
            first_hypothesis=u[0][1],
            distinct_forecasts=len(u),
        )
        for k, u in candidates.items()
    ]
    if not info["remaining"]:
        return stop("stop", "limit")
    bids = []
    for name in [None] if batch else list(jobs):
        for j, probe in enumerate(probes):
            if (probe if batch else name) in used:
                continue
            keys = jobs if batch else [name]
            gain = missing = Fraction(0)
            for k in keys:
                rescued, unavailable = benefit(candidates[k], j)
                gain += rescued
                missing += unavailable
            net = gain * d["benefit"] - cost
            if net > 0:
                bids.append(
                    (
                        net,
                        -missing,
                        dict(
                            job=name,
                            probe=probe,
                            expected_gain=str(gain),
                            expected_unavailable=str(missing),
                            fee=cost,
                            net=str(net),
                        ),
                    )
                )
    if not bids:
        return stop("stop", "no_profitable_measurement")
    winner = max(bids, key=lambda r: r[:2])
    return dict(info, mode="check", next=winner[2])
