"""Form a research hypothesis from externally pinned, reviewed paired outcomes.

The caller supplies all three pins outside the modeled content. Never route
ordinary CLI data here. This API has no powers to enable reuse or approve action.
"""

from .review import (
    adjudicated_rows,
    identifier,
    integer,
    fields,
    require,
    digest,
    MAX_AGE_DAYS,
)
from cq_advisor.rehearse import analyze


def propose(
    plan,
    reviews,
    measurements,
    features,
    *,
    plan_pin,
    review_pin,
    feature_pin,
    day,
    setup,
    enabled=False,
    simulation=False,
):
    require(type(enabled) is bool, "explicit switch required")
    if not enabled:
        return dict(advisory_only=True, mode="inactive", reason="disabled")
    rows = adjudicated_rows(
        plan, reviews, measurements, plan_pin, review_pin, simulation
    )
    identifier(feature_pin)
    fields(features, "schema plan day fields records", "plan")
    require(
        features["schema"] == "paired-context-v1" and features["plan"] == plan_pin,
        "feature plan mismatch",
    )
    integer(features["day"], 0, plan["day"])
    integer(day, reviews["day"], 100000)
    require(digest(features) == feature_pin, "feature pin mismatch")
    items = features["records"]
    require(type(items) is list and len(items) == len(rows), "incomplete feature panel")
    seen = {}
    for item in items:
        fields(item, "unit seen", "unit")
        require(item["unit"] not in seen, "repeated feature unit")
        seen[item["unit"]] = item["seen"]
    require(set(seen) == {row["unit"] for row in rows}, "unmatched evidence")
    alerts = []
    if any(day - r["day"] > MAX_AGE_DAYS for r in rows):
        alerts.append("stale comparison")
    if any(r["outcome"] in ("control_failed", "both_failed") for r in rows):
        alerts.append("unavailable baseline")
    if any(max(r["cost"], r["base_cost"]) > plan["budget"] for r in rows):
        alerts.append("cap exceeded")
    audit = dict(
        plan=plan_pin,
        review=review_pin,
        features=feature_pin,
        scope=plan["scope"],
        candidate_failures=sum(r["outcome"] == "candidate_failed" for r in rows),
        unexpected=sum(r["forecast"] != r["outcome"] for r in rows),
        adverse_units=[
            r["unit"]
            for r in rows
            if r["delta"] < 0 or r["outcome"] in ("candidate_failed", "both_failed")
        ],
        reuse_authorized=False,
    )
    if alerts:
        return dict(advisory_only=True, mode="review", alerts=alerts, history=audit)
    records = [
        dict(source=r["batch"], unit=r["unit"], seen=seen[r["unit"]], delta=r["delta"])
        for r in rows
    ]
    # The adjudicated increment already includes recorded method and control costs.
    report = analyze(
        features["fields"],
        records,
        0,
        setup,
        scope="simulation" if simulation else "reviewed history",
    )
    return dict(report, history=audit)
