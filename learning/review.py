"""Pure advisory selection over a complete, externally pinned experiment.

No writes, signing, model calls, operator bootstrap, trust mutation or CQ verdicts.
The caller must source BOTH pins and the current request outside model output.
"""

from collections import defaultdict
from hashlib import sha256
import json
import re


MAX_AGE_DAYS = 30
MIN_WINS = 4
MIN_BATCHES = 2
MIN_MARGIN = 20  # units per 10,000 of gross utility
HEX = re.compile("[0-9a-f]{64}")


class InvalidEvidence(ValueError):
    """The packet is unusable. Do not retry with a filtered subset."""


def digest(record):
    """Identity of JSON data only. This does not establish who supplied it."""
    payload = json.dumps(record, sort_keys=True, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    return sha256(payload.encode("ascii")).hexdigest()


def require(condition, reason):
    if not condition:
        raise InvalidEvidence(reason)


def fields(obj, keys, ids=""):
    require(type(obj) is dict and set(obj) == set(keys.split()), "unexpected or missing fields")
    for key in ids.split():
        identifier(obj[key])


def identifier(value):
    require(type(value) is str and HEX.fullmatch(value) is not None, "invalid content identifier")


def integer(value, low=0, high=10000):
    require(type(value) is int and low <= value <= high, "integer outside permitted range")


def adjudicated_rows(plan, reviews, measurements, plan_pin, review_pin, simulation):
    """Validate external bindings and arithmetic. Never generate review records."""
    identifier(plan_pin)
    identifier(review_pin)
    require(type(simulation) is bool, "explicit scope required")
    fields(plan, "schema scope producer assessor candidate control rubric day budget trials",
           "producer assessor candidate control rubric")
    require(plan["schema"] == "reuse-plan-v1", "unknown plan schema")
    require(plan["scope"] == ("simulation" if simulation else "operator"), "wrong evidence scope")
    require(plan["producer"] != plan["assessor"], "producer cannot assess its own work")
    require(plan["candidate"] != plan["control"], "control must be distinct")
    integer(plan["budget"], 1)
    integer(plan["day"], 0, 100000)
    require(type(plan["trials"]) is list and 0 < len(plan["trials"]) <= 4096, "invalid trial count")
    locked = {}
    for trial in plan["trials"]:
        fields(trial, "unit context batch forecast", "unit context batch")
        require(trial["forecast"] in ("gain", "loss", "tie"), "invalid forecast")
        require(trial["unit"] not in locked, "repeated unit")
        locked[trial["unit"]] = trial
    require(digest(plan) == plan_pin, "plan pin mismatch")
    fields(reviews, "schema plan assessor day records", "plan assessor")
    require(reviews["schema"] == "reuse-review-v1", "unknown review schema")
    require(reviews["plan"] == plan_pin and reviews["assessor"] == plan["assessor"], "review mismatch")
    integer(reviews["day"], plan["day"] + 1, 100000)
    records = reviews["records"]
    require(type(records) is list and type(measurements) is list and
            len(records) == len(measurements) == len(locked), "incomplete denominator")
    bound = {}
    for receipt in records:
        fields(receipt, "unit evidence outcome delta", "unit evidence")
        integer(receipt["delta"], -20000, 20000)
        require(receipt["unit"] in locked and receipt["unit"] not in bound, "unknown or repeated review")
        bound[receipt["unit"]] = receipt
    require(digest(reviews) == review_pin, "review pin mismatch")
    artifacts = set()
    rows = []
    for m in measurements:
        fields(m, "plan unit context candidate control day candidate_trace control_trace "
               "quality base_quality cost base_cost status",
               "plan unit context candidate control candidate_trace control_trace")
        require(m["unit"] in bound, "unknown or repeated measurement")
        trial = locked[m["unit"]]
        receipt = bound.pop(m["unit"])
        require(m["plan"] == plan_pin and m["context"] == trial["context"] and
                m["candidate"] == plan["candidate"] and m["control"] == plan["control"], "identity mismatch")
        integer(m["day"], plan["day"] + 1, reviews["day"])
        for name in ("candidate_trace", "control_trace"):
            require(m[name] not in artifacts, "repeated trace")
            artifacts.add(m[name])
        for name in ("quality", "base_quality", "cost", "base_cost"):
            integer(m[name])
        require(m["status"] in ("paired", "candidate_failed", "control_failed", "both_failed"),
                "unexpected status")
        if m["status"] in ("candidate_failed", "both_failed"):
            require(m["quality"] == 0, "failed candidate cannot claim payoff")
        if m["status"] in ("control_failed", "both_failed"):
            require(m["base_quality"] == 0, "failed control cannot claim payoff")
        delta = m["quality"] - m["base_quality"] - m["cost"] + m["base_cost"]
        outcome = ("gain" if delta > 0 else "loss" if delta < 0 else "tie")
        if m["status"] != "paired":
            outcome = m["status"]
        require(digest(m) == receipt["evidence"], "measurement digest mismatch")
        require((receipt["outcome"], receipt["delta"]) == (outcome, delta), "review arithmetic mismatch")
        rows.append({**trial, "outcome": outcome, "delta": delta, "cost": m["cost"],
                     "base_cost": m["base_cost"], "day": m["day"], "evidence": receipt["evidence"]})
    return sorted(rows, key=lambda row: row["unit"])


def advise(plan, reviews, measurements, request, *, plan_pin, review_pin,
           enabled=True, simulation=False):
    """Return a suggestion only. Invalid records raise InvalidEvidence."""
    fields(request, "candidate control rubric context unit day remaining attempts",
           "candidate control rubric context unit")
    integer(request["day"], 0, 100000)
    integer(request["remaining"])
    integer(request["attempts"], 0, 100000)
    require(type(enabled) is bool, "explicit switch required")
    rows = adjudicated_rows(plan, reviews, measurements, plan_pin, review_pin, simulation)
    require(request["day"] >= reviews["day"], "future review")
    groups = defaultdict(list)
    for r in rows:
        groups[r["context"]].append(r)
    losses = [r for r in rows if r["outcome"] in ("loss", "candidate_failed", "both_failed")]
    gains = {r["context"] for r in rows if r["outcome"] == "gain"}
    context_summary = {
        k: {"n": len(group), "net_sum": sum(r["delta"] for r in group),
            "gains": sum(r["outcome"] == "gain" for r in group),
            "losses": sum(r["outcome"] == "loss" for r in group),
            "ties": sum(r["outcome"] == "tie" for r in group),
            "invalid_pairs": sum(r["outcome"] not in ("gain", "loss", "tie") for r in group)}
        for k, group in sorted(groups.items())}
    # Always expose contrary evidence, including stale, out-of-context and failed trials.
    result = {"scope": plan["scope"], "advisory_only": True, "plan": plan_pin, "review": review_pin,
              "candidate": plan["candidate"], "contexts": context_summary, "trials": rows,
              "adverse_units": [r["unit"] for r in losses],
              "surprises": [r["unit"] for r in rows if r["forecast"] != r["outcome"]],
              "possible_negative_transfer": sorted({r["context"] for r in losses if gains - {r["context"]}})}
    group = groups.get(request["context"], [])
    support = [r for r in group if r["outcome"] == r["forecast"] == "gain"]
    reasons = []
    if not enabled:
        reasons.append("disabled")
    if any(plan[k] != request[k] for k in ("candidate", "control", "rubric")):
        reasons.append("identity_changed")
    if not group:
        reasons.append("unseen_context")
    if request["attempts"] or any(r["unit"] == request["unit"] for r in rows):
        reasons.append("repeat")
    if request["remaining"] < plan["budget"]:
        reasons.append("insufficient_budget")
    if group:
        if any(request["day"] - r["day"] > MAX_AGE_DAYS for r in group):
            reasons.append("stale")
        if any(r["outcome"] != "gain" or r["delta"] < MIN_MARGIN for r in group):
            reasons.append("adverse_or_small_effect")
        if any(r["cost"] > r["base_cost"] or max(r["cost"], r["base_cost"]) > plan["budget"]
               for r in group):
            reasons.append("cost_or_cap_regression")
        if len(support) < MIN_WINS or len({r["batch"] for r in support}) < MIN_BATCHES:
            reasons.append("insufficient_predicted_replication")
    return {**result, "mode": "abstain" if reasons else "consider", "reasons": reasons,
            "matched": len(group), "predicted_wins": len(support)}
