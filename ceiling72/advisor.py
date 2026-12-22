"""Policy advice only. No model, source retrieval, host or audit privileges."""

import hashlib
import json
import re
from .engine import solve
from .gain import decide


def require(test):
    if not test:
        raise ValueError("invalid capacity, outcome, scope or charge")


def identifier(s):
    return type(s) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}", s)


def units(n, m=10**9):
    return type(n) is int and 0 <= n <= m


def inspect_rows(values, fields):
    require(type(values) is list and 1 <= len(values) <= 256)
    require(
        all(
            type(row) is dict and set(row) == fields and identifier(row["id"])
            for row in values
        )
    )
    ids = [row["id"] for row in values]
    require(len(set(ids)) == len(ids))
    return ids


def explain(result, names):
    return dict(
        plan=[names[i] for i in result["plan"]],
        ceiling=result["ceiling"],
        rival=[names[i] for i in result["rival"]],
        net_witness=dict(zip(names, result["witness"], strict=True)),
    )


def advise(x):
    require(type(x) is dict and x.get("mode") in ("price", "learn"))
    fixed = {"scope", "mode", "reviewed", "current", "limit", "targets"}
    learning = x["mode"] == "learn"
    require(
        set(x)
        == fixed
        | (
            {"history", "budget", "batches", "protected", "objective"}
            if learning
            else {"training_fee"}
        )
    )
    require(
        identifier(x["scope"]) and type(x["reviewed"]) is type(x["current"]) is bool
    )
    targets = x["targets"]
    names = inspect_rows(
        targets, {"id", "remaining"} if learning else {"id", "low", "high"}
    )
    require(units(x["limit"], len(names)))
    out = dict(authority=False, advisory_only=True, mode="review", next=None)
    if not learning:
        require(units(x["training_fee"], 10**12))
        require(
            all(
                type(r["low"]) is type(r["high"]) is int
                and -(10**9) <= r["low"] <= r["high"] <= 10**9
                for r in targets
            )
        )
        if not (x["reviewed"] and x["current"]):
            return dict(out, reason="check_scope")
        result = solve([(r["low"], r["high"]) for r in targets], x["limit"])
        reject = result["ceiling"] <= x["training_fee"]
        return dict(
            out,
            mode="skip" if reject else "review",
            reason="cannot_strictly_pay" if reject else "benefit_unproven",
            fallback=explain(result, names),
            best_net=result["ceiling"] - x["training_fee"],
        )
    require(type(x["protected"]) is bool and x["objective"] in ("reproduce", "value"))
    require(all(units(r["remaining"]) for r in targets))
    counts = [r["remaining"] for r in targets]
    batches = x["batches"]
    ids = inspect_rows(batches, {"id", "missed", "kept", "digest"})
    require(
        all(
            units(r["missed"])
            and units(r["kept"])
            and type(r["digest"]) is str
            and re.fullmatch("[a-f0-9]{64}", r["digest"])
            for r in batches
        )
    )
    require(len({b["digest"] for b in batches}) == len(batches))
    require(
        units(x["budget"])
        and type(x["history"]) is list
        and len(x["history"]) <= min(len(batches), x["budget"])
    )
    spans = [[0 if x["protected"] else -r["kept"], r["missed"]] for r in batches]
    body = {k: v for k, v in x.items() if k != "history"}
    contract = hashlib.sha256(
        b"ceiling72/1\n"
        + json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    observed = {}
    failed = []
    for event in x["history"]:
        require(
            type(event) is dict
            and set(event)
            == {"id", "contract", "state", "digest", "gained", "lost", "fee"}
        )
        require(
            event["contract"] == contract
            and event["id"] in ids
            and type(event["fee"]) is int
            and event["fee"] == 1
        )
        j = ids.index(event["id"])
        require(event["digest"] == batches[j]["digest"] and j not in observed)
        lo, hi = spans[j]
        require(units(event["lost"], -lo) and units(event["gained"], hi))
        if event["state"] == "unparsed":
            require(event["gained"] == event["lost"] == 0)
            failed.append(ids[j])
        else:
            require(event["state"] == "checked")
        observed[j] = event["gained"] - event["lost"]
    out.update(
        contract=contract,
        spent=len(observed),
        remaining=x["budget"] - len(observed),
        unparsed=failed,
    )
    if not (x["reviewed"] and x["current"]):
        return dict(out, reason="check_scope")
    denominator = sum(hi - lo for lo, hi in spans)
    d = decide(counts, denominator, spans, observed, x["limit"], x["protected"])

    def named(plan):
        return [names[i] for i in plan]

    # Each region can be forced at the indicated price only with favorable
    # replies. Never spend the last calls chasing an unaffordable region.
    affordable_net = max(
        (r["net"] for r in d["regions"] if r["fewest"] <= out["remaining"]),
        default=None,
    )
    # While two selections are possible, replies can keep an adjacent pair
    # of gains on opposite sides of a boundary feasible until the last
    # nonconstant batch. Gain intervals contain every intervening integer.
    worst = 0 if d["fixed"] is not None else sum(
        i not in observed and lo < hi for i, (lo, hi) in enumerate(spans)
    )
    out.update(
        fallback=explain(d["base"], names),
        eligible=denominator,
        best_net=d["bound"],
        best_net_within_budget=affordable_net,
        minimum_additional_calls=min(r["fewest"] for r in d["regions"]),
        worst_case_additional_calls=worst,
        alternatives=[dict(r, plan=named(r["plan"])) for r in d["regions"]],
    )
    if d["fixed"] is not None:
        return dict(
            out, mode="stop", reason="fixed_deployment", selected=named(d["fixed"])
        )
    if x["objective"] == "value" and (affordable_net is None or affordable_net <= 0):
        return dict(
            out,
            mode="skip",
            reason="cannot_strictly_pay"
            if d["bound"] <= 0
            else "cannot_strictly_pay_within_budget",
            selected=out["fallback"]["plan"],
        )
    if affordable_net is None:
        return dict(out, reason="budget")
    j = d["next_index"]
    return dict(
        out,
        mode="ask",
        reason="deployment_can_change",
        next=dict(id=ids[j], digest=batches[j]["digest"], fee=1),
    )
