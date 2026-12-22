"""Plan one question. The caller retains all evidence and execution authority."""

from copy import deepcopy
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json
import re
from .exact import require
from small73.plan import select


def name(x):
    return type(x) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", x)


def stamp(obj):
    raw = json.dumps(
        obj, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()
    return sha256(b"group73/2\n" + raw).hexdigest()


# Reuse only plans. No names, digests, scopes, answers or query history in the key.
@lru_cache(maxsize=128)
def _plan(p, floors, limit, legacy=False):
    return select(p, floors, limit, legacy=legacy)


def advise(x):
    require(
        type(x) is dict
        and set(x)
        == {"scope", "current", "reviewed", "full_report", "items", "limit", "history"}
    )
    require(
        all(type(x[k]) is bool for k in ("current", "reviewed", "full_report"))
        and name(x["scope"])
    )
    items = x["items"]
    require(type(items) is list and 1 <= len(items) <= 6)
    n = len(items)
    for r in items:
        require(
            type(r) is dict
            and set(r) == {"id", "digest", "estimate", "floor"}
            and name(r["id"])
        )
        require(type(r["digest"]) is str and re.fullmatch(r"[0-9a-f]{64}", r["digest"]))
        require(
            type(r["estimate"]) is type(r["floor"]) is int
            and 0 <= r["floor"] <= r["estimate"] < 100
            and r["estimate"] > 0
        )
    names = [r["id"] for r in items]
    require(
        len(set(k.lower() for k in names)) == len(set(r["digest"] for r in items)) == n
    )
    limit = x["limit"]
    require(
        type(limit) is int
        and 0 <= limit <= n + 2
        and type(x["history"]) is list
        and len(x["history"]) <= limit
    )
    out = dict(authority=False, advisory_only=True, mode="review", next=None)
    if not (x["reviewed"] and x["current"]):
        return dict(out, reason="check_scope")
    if x["full_report"]:
        require(not x["history"])
        return dict(out, mode="skip", reason="prefer_full_report")
    if limit < n:
        require(not x["history"])
        return dict(out, reason="insufficient_budget", minimum=n)
    spec = {k: v for k, v in x.items() if k != "history"}
    contract = stamp(spec)
    log = x["history"]
    if log:
        require(type(log[0]) is dict)
    # Keep outstanding 0.30.0 jobs on their original tree throughout replay.
    legacy = bool(log and log[0].get("contract") == contract)
    if n >= 4 and not legacy:
        contract = stamp({"group_v3": spec})
    p = [Fraction(r["estimate"], 100) for r in items]
    floors = [Fraction(r["floor"], 100) for r in items]
    tree, policy = _plan(tuple(p), tuple(floors), limit, n >= 4 and legacy)
    worlds = list(range(1 << n))
    events = []
    previous = contract

    def labels(mask):
        return [s for i, s in enumerate(names) if mask & (1 << i)]

    for row in x["history"]:
        mask = tree.status(events)[0]
        require(
            mask
            and type(row) is dict
            and set(row) == {"contract", "previous", "ids", "fee", "result"}
        )
        require(
            row["contract"] == contract
            and row["previous"] == previous
            and row["ids"] == labels(mask)
            and type(row["fee"]) is int
            and row["fee"] == 1
        )
        if row["result"] == "unavailable":
            require(len(events) + 1 == len(x["history"]))
            return dict(
                out,
                reason="missing_evidence",
                contract=contract,
                receipt=stamp(row),
                spent=len(events) + 1,
                remaining=limit - len(events) - 1,
            )
        require(row["result"] in ("pass", "fail"))
        bit = row["result"] == "pass"
        events.append((mask, bit))
        previous = stamp(row)
        worlds = [w for w in worlds if ((w & mask) == mask) == bit]
        require(worlds)
    mask, yes, no = tree.status(events)
    always = sum(1 << i for i in range(n) if all(w & (1 << i) for w in worlds))
    never = sum(1 << i for i in range(n) if not any(w & (1 << i) for w in worlds))
    require((yes & always) == yes and (no & never) == no)
    spent = len(events)
    out.update(
        contract=contract,
        spent=spent,
        remaining=limit - spent,
        plan=deepcopy(policy),
        possible=len(worlds),
        established_pass=labels(always),
        established_fail=labels(never),
        unresolved=labels(((1 << n) - 1) ^ (always | never)),
        receipt=previous,
    )
    if not mask:
        require(len(worlds) == 1 and yes == always and no == never)
        return dict(out, mode="done", reason="statuses_forced")
    require(spent < limit and 0 < sum((w & mask) == mask for w in worlds) < len(worlds))
    proposal = dict(contract=contract, previous=previous, ids=labels(mask), fee=1)
    return dict(
        out,
        mode="ask",
        next=proposal,
        reason="individual_only" if tree.bound == n else "bounded_plan",
    )
