"""Read-only, model-independent what-if analysis with priced verified checks."""

from fractions import Fraction
from hashlib import sha256
import json
import re
from .value import evaluate
from .engine import require


def ident(s):
    return type(s) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}", s)


def positive(n):
    return type(n) is int and 1 <= n <= 1000000


def parsed(d):
    require(
        type(d) is dict
        and set(d)
        == {"scope", "current", "reviewed", "budget", "rows", "labels", "history"}
    )
    require(
        ident(d["scope"]) and type(d["current"]) is bool and type(d["reviewed"]) is bool
    )
    require(type(d["budget"]) is int and 0 <= d["budget"] <= 10000000)
    rows, labels, history = d["rows"], d["labels"], d["history"]
    require(
        type(rows) is list
        and type(labels) is list
        and type(history) is list
        and 1 <= len(rows) == len(labels) <= 10
        and len(history) <= 10
    )
    require(all(ident(s) for s in labels) and len(set(labels)) == len(labels))
    ids = []
    weights = []
    for row in rows:
        require(type(row) is dict and set(row) == {"id", "value", "price", "weights"})
        require(
            ident(row["id"])
            and row["id"] not in ids
            and positive(row["value"])
            and positive(row["price"])
        )
        w = row["weights"]
        require(
            type(w) is dict
            and w
            and set(w) <= set(labels)
            and all(positive(x) for x in w.values())
        )
        weights.append({j: w[name] for j, name in enumerate(labels) if name in w})
        ids.append(row["id"])
    payload = {k: d[k] for k in ("scope", "budget", "labels", "rows")}
    tag = sha256(
        b"cq-match-1\0"
        + json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return rows, labels, ids, weights, tag


def advise(d):
    rows, labels, ids, weights, tag = parsed(d)
    checked = []
    seen = set()
    paid = 0
    stale = False
    for obs in d["history"]:
        require(type(obs) is dict and obs.get("state") in ("verified", "expired"))
        verified = obs["state"] == "verified"
        require(
            set(obs)
            == {"id", "fee", "state", "contract"} | ({"label"} if verified else set())
        )
        require(
            ident(obs["id"])
            and positive(obs["fee"])
            and type(obs["contract"]) is str
            and re.fullmatch("[0-9a-f]{64}", obs["contract"])
        )
        if verified:
            require(ident(obs["label"]))
        paid += obs["fee"]
        if obs["contract"] != tag or obs["id"] not in ids:
            stale = True
            continue
        i = ids.index(obs["id"])
        if obs["fee"] != rows[i]["price"] or i in seen:
            stale = True
        seen.add(i)
        if verified:
            if obs["label"] not in labels:
                stale = True
            else:
                checked.append((i, labels.index(obs["label"])))
    result = dict(
        authority=False,
        advisory_only=True,
        contract=tag,
        spent=paid,
        remaining=max(0, d["budget"] - paid),
        mode="review",
        next=None,
    )
    if stale or paid > d["budget"] or not d["reviewed"] or not d["current"]:
        return dict(result, reason="review_scope_history_or_budget")
    allowed = {
        i
        for i, r in enumerate(rows)
        if i not in seen and r["price"] <= result["remaining"]
    }
    try:
        table = evaluate(weights, [r["value"] for r in rows], checked, allowed)
    except ValueError:
        return dict(result, reason="no_consistent_assignment")
    total = table["total"]

    def fmt(x):
        return str(Fraction(x, total))

    def names(plan):
        return {key: labels[j] for key, j in zip(ids, plan, strict=True)}

    proposed = table["plan"]
    forced = [ids[i] for i, row in enumerate(table["marginals"]) if len(row) == 1]
    result.update(
        mode="stop",
        reason="no_positive_affordable_check",
        proposal=names(proposed),
        forced=forced,
        expected_value=fmt(table["utility"]),
        conditional=True,
        options=[],
        ties=[],
    )
    if len(forced) == len(rows):
        result["reason"] = "unique_under_constraints"
    elif not allowed & set(table["options"]):
        result["reason"] = "no_untried_affordable_ambiguity"
    ranked = []
    for i, item in table["options"].items():
        fee = rows[i]["price"]
        net = item["gain"] - fee * total
        branches = []
        for j, case in item["branches"].items():
            changed = [
                ids[a]
                for a, k in enumerate(case["plan"])
                if k != proposed[a] and a != i
            ]
            branches.append(
                dict(
                    label=labels[j],
                    probability=fmt(case["total"]),
                    proposal=names(case["plan"]),
                    other_changes=changed,
                )
            )
        result["options"].append(
            dict(
                id=ids[i],
                fee=fee,
                gain=fmt(item["gain"]),
                net=fmt(net),
                returns=branches,
            )
        )
        if net > 0:
            ranked.append((-net, fee, i))
    if ranked:
        best, price, index = min(ranked)
        ties = [ids[i] for neg, fee, i in ranked if neg == best]
        result.update(
            mode="check",
            reason="positive_conditional_net",
            ties=ties,
            next=dict(id=ids[index], fee=price, net=fmt(-best)),
        )
    return result
