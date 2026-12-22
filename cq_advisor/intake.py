"""Non-authoritative triage before spending on forecasts or search."""

from .plan import label, number, require


def frame(
    request,
    *,
    outcome="",
    metric="",
    target="",
    limit="",
    baseline="",
    bottleneck="",
    assumption="",
    hard_constraint="",
    proxy="",
    simple=False,
    budget=None,
    record=(),
):
    """Structure a host's interpretation. Never infer stakeholder permission."""
    require(label(request) and type(simple) is bool, "need the requested action")
    require(budget is None or number(budget, hi=1000), "invalid available budget")
    require(
        type(record) in (tuple, list) and len(record) <= 128, "invalid progress history"
    )
    result = dict(
        advisory_only=True, request=request, alerts=[], challenges=[], strategies=[]
    )
    if simple and not record:
        return dict(
            result, mode="inactive", reason="routine task without a material dispute"
        )
    fields = dict(
        outcome=outcome,
        metric=metric,
        target=target,
        limit=limit,
        baseline=baseline,
        bottleneck=bottleneck,
        assumption=assumption,
        hard_constraint=hard_constraint,
        proxy=proxy,
    )
    require(all(v == "" or label(v) for v in fields.values()), "invalid field")
    result["brief"] = fields
    missing = [k for k in ("outcome", "metric", "target", "limit") if not fields[k]]
    if missing:
        return dict(
            result,
            mode="clarify",
            missing=missing,
            question="Which observable change would make this request worthwhile, by what threshold and within which limits?",
        )
    if budget == 0:
        return dict(result, mode="inactive", reason="no budget for another experiment")
    if not baseline:
        result["challenges"].append(
            "Measure the current outcome before attributing an improvement."
        )
    if assumption:
        result["challenges"].append(
            f"Check whether relaxing '{assumption}' changes the feasible choices. Preserve explicit constraints."
        )
    if proxy and proxy != metric:
        result["challenges"].append(
            f"Look for a case where {proxy} improves but {metric} worsens."
        )
    # Only independently measured progress belongs in this optional record.
    for event in record:
        require(
            type(event) is dict
            and set(event) == {"strategy", "source", "progress", "proxy_gain", "cost"}
            and label(event["strategy"])
            and label(event["source"])
            and number(event["cost"], 1e-10, 1000)
            and all(number(event[k], -1, 1) for k in ("progress", "proxy_gain")),
            "invalid progress event",
        )
    if len({r["source"].strip() for r in record}) < len(record):
        result["alerts"].append("duplicate evidence")
    if any(r["proxy_gain"] > 0 and r["progress"] <= 0 for r in record):
        result["alerts"].append("proxy improved without verified progress")
    if len(record) >= 2 and all(r["progress"] <= 0 for r in record[-2:]):
        result["alerts"].append("stagnation")
        if record[-1]["strategy"] == record[-2]["strategy"]:
            result["alerts"].append("repeated ineffective strategy")
    if len(record) >= 3:
        rate = [r["progress"] / r["cost"] for r in record[-3:]]
        if rate[0] > rate[1] > rate[2] >= 0:
            result["alerts"].append("falling verified progress per cost")
    if "duplicate evidence" in result["alerts"]:
        return dict(
            result, mode="review", reason="deduplicate or reconcile before updating"
        )
    issue = bottleneck or "the largest measured source of loss"
    result["strategies"] = [
        dict(
            route="baseline",
            proposal=f"Keep the current process. Measure {metric} within {limit}.",
        ),
        dict(
            route="direct",
            proposal=f"Change only {issue}. Compare {metric} on matched inputs.",
        ),
        dict(
            route="counterexample",
            proposal=f"Hold {outcome} fixed and change presentation or order. Reject a solution whose result depends on the presentation.",
        ),
        dict(
            route="independent reconstruction",
            proposal=f"Borrow fault isolation from engineering. Reconstruct {metric} from a second observable that bypasses {issue}. Test disagreement first.",
        ),
    ]
    if result["alerts"]:
        return dict(
            result,
            mode="reframe",
            reason="suspend the current tactic and inspect the last adverse observation",
        )
    return dict(
        result, mode="design", reason="compare rival predictions before spending"
    )
