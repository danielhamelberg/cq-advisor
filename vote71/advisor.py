"""Pure advisory API. Bind purchased replies to the exact original batches."""

import hashlib
import json
import re
from .engine import decide, outcomes
from .calibrate import compile_archive, inspect


def check(ok):
    if not ok:
        raise ValueError("invalid batch or inconsistent evidence")


def name(s):
    return type(s) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", s)


def valid(request):
    check(type(request) is dict)
    mode = request.get("mode")
    check(mode in ("calibrate", "apply"))
    fields = {
        "mode",
        "scope",
        "current",
        "reviewed",
        "budget",
        "labels",
        "groups",
        "history",
    }
    if mode == "apply":
        fields.add("weight")
        check(type(request.get("weight")) is int and request["weight"] in range(4))
    check(set(request) == fields and name(request["scope"]))
    check(type(request["reviewed"]) is type(request["current"]) is bool)
    check(type(request["budget"]) is int and 0 <= request["budget"] <= 10**12)
    labels, groups, history = request["labels"], request["groups"], request["history"]
    check(
        type(labels) is list
        and 2 <= len(labels) <= 32
        and all(name(k) for k in labels)
        and len(labels) == len(set(labels))
    )
    check(
        type(groups) is list
        and 1 <= len(groups) <= 128
        and type(history) is list
        and len(history) <= len(groups)
    )
    lookup = {}
    digests = set()
    items = set()
    for g in groups:
        check(type(g) is dict and set(g) == {"id", "fee", "digest", "rows"})
        check(name(g["id"]) and g["id"] not in lookup)
        check(
            type(g["digest"]) is str
            and re.fullmatch("[a-f0-9]{64}", g["digest"])
            and g["digest"] not in digests
        )
        digests.add(g["digest"])
        lookup[g["id"]] = g
        check(
            type(g["fee"]) is int
            and 1 <= g["fee"] <= 10**9
            and type(g["rows"]) is list
            and 1 <= len(g["rows"]) <= 64
        )
        for r in g["rows"]:
            required = (
                {"id", "votes", "label"} if mode == "calibrate" else {"id", "votes"}
            )
            check(
                type(r) is dict
                and set(r) == required
                and name(r["id"])
                and r["id"] not in items
            )
            items.add(r["id"])
            check(len(items) <= 1024)
            check(
                type(r["votes"]) is list
                and len(r["votes"]) == 3
                and all(k in labels for k in r["votes"])
            )
            if mode == "calibrate":
                check(r["label"] in labels)
    frozen = {k: v for k, v in request.items() if k != "history"}
    contract = hashlib.sha256(
        b"vote71/1\n"
        + json.dumps(frozen, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    paid = {}
    spent = 0
    failed = []
    for event in history:
        check(
            type(event) is dict
            and set(event) == {"id", "digest", "fee", "contract", "state", "replies"}
        )
        k = event["id"]
        check(
            name(k) and k in lookup and k not in paid and event["contract"] == contract
        )
        group = lookup[k]
        check(
            event["digest"] == group["digest"]
            and type(event["fee"]) is int
            and event["fee"] == group["fee"]
        )
        spent += event["fee"]
        check(spent <= request["budget"])
        replies = event["replies"]
        if event["state"] == "unparsed":
            check(replies == [])
            failed.append(k)
            paid[k] = [None] * len(group["rows"])
        else:
            check(
                event["state"] == "received"
                and type(replies) is list
                and len(replies) == len(group["rows"])
                and all(v in labels for v in replies)
            )
            paid[k] = replies
    return contract, lookup, paid, spent, failed


def advise(request):
    contract, lookup, paid, spent, failed = valid(request)
    left = request["budget"] - spent
    out = dict(
        authority=False,
        advisory_only=True,
        contract=contract,
        spent=spent,
        remaining=left,
        unparsed=failed,
        next=None,
        mode="review",
    )
    if not request["current"] or not request["reviewed"]:
        return dict(out, reason="review_scope")
    groups, labels = request["groups"], request["labels"]
    if request["mode"] == "calibrate":
        result = inspect(compile_archive(groups, labels), paid, left)
        key = result.pop("next_id")
        out.update(result)
        if result["weight"] is not None:
            return dict(out, mode="stop", reason="same_weight_all_replies")
    else:
        w = request["weight"]
        retained = []
        skip = []
        active = []
        decisions = {}
        for g in groups:
            k = g["id"]
            relevant = []
            for i, r in enumerate(g["rows"]):
                v = r["votes"]
                if len(outcomes(v, w, labels)) > 1:
                    relevant.append(r["id"])
                answer = paid[k][i] if k in paid else None
                decisions[r["id"]] = decide(v, answer, w)
            active.extend(relevant)
            if k not in paid:
                (retained if relevant else skip).append(k)
        required = sum(lookup[k]["fee"] for k in retained)
        out.update(active=active, required=required, omit=skip, retain=retained)
        if not retained:
            return dict(
                out,
                mode="stop",
                reason="same_decisions_all_replies",
                decisions=decisions,
            )
        key = retained[0] if required <= left else None
    if key is None:
        return dict(out, reason="budget")
    g = lookup[key]
    return dict(
        out,
        mode="ask",
        reason="full_context",
        next=dict(
            id=key, digest=g["digest"], fee=g["fee"], rows=[r["id"] for r in g["rows"]]
        ),
    )
