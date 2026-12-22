"""Extra public interface checks. Frozen research policies are imported unchanged."""

import re
from . import adapter, clauses, omission


def _word(term):
    base = re.escape(term.casefold().replace("-", " "))
    if base.endswith("ies"):
        return base[:-3] + "(?:y|ies)"
    if base.endswith("y"):
        return base[:-1] + "(?:y|ies)"
    if base.endswith("s") and not base.endswith("ss"):
        base = base[:-1]
    return base + "(?:s|es)?"


def concern(terms, brief):
    exposure, success, gross, cost = map(_word, terms)
    for text in brief:
        s = text.casefold().replace("-", " ")
        if re.search(
            r"\d|[$€£<>≤≥]|\b(?:ceilings?|caps?|capped|floors?|budget|limit\w*|prohibit\w*|constraint\w*|thresholds?|require\w*|except|bann?ed|disqualif\w*)\b",
            s,
        ):
            return "Confirm restrictions, budget and eligibility first."
        if re.search(
            r"\b(?:reject\w*|veto\w*|oppos\w*|block\w*|overturn\w*|not|never|refus\w*|denied|rescinded)\b",
            s,
        ) and re.search(
            r"\b(?:withdraw\w*|retract\w*|cancel\w*|abandon\w*|remov\w*|retire\w*|revok\w*)\b",
            s,
        ):
            return "Check whether the change of priority actually took effect."
        if re.search(
            r"\b(?:prior|previous|earlier|baseline|before|last)\b.*(?:\b(?:minus|less|subtract\w*)\b|−)",
            s,
        ) or re.search(r"\bsubtract\w*\b|[−]|\s-\s", text.casefold()):
            return "Check the subtraction order and period."
        if re.search(rf"\b{cost}\b.*\b(?:minus|less|net of|after)\b.*\b{gross}\b", s):
            return "The supported net is gross less cost."
        if re.search(r"\b(?:per|divided by|for each|for every|out of)\b|/", s):
            if not re.search(
                rf"\b{success}\b\s*(?:per|divided by|for each|for every|out of|/)\s*(?:a |an |one )?{exposure}\b",
                s,
            ):
                return "Confirm the numerator and denominator."
        if re.search(
            r"\b(?:rates?|ratios?|fractions?|shares?|proportions?)\b", s
        ) and not re.search(rf"\b(?:{success}|conversion)\b", s):
            return "The rate might concern an unavailable outcome."
    return None


def briefs(rows, terms, briefs, replies=None):
    raw = clauses.review(rows, terms, briefs)
    concerns = [concern(terms, pair) for pair in briefs]
    pending = raw["review_indices"]
    active = [j for j in pending if not concerns[j]]
    if replies is not None:
        if type(replies) is not list or len(replies) != len(active):
            raise ValueError("one interpretation per remaining request required")
        accepted = dict(zip(active, replies))
        raw = clauses.review(
            rows, terms, briefs, [accepted.get(j, "Q0") for j in pending]
        )
    for row, reason in zip(raw["results"], concerns):
        if reason:
            row.update(
                mode="clarify",
                leaders=[],
                options=[],
                clause=None,
                code=None,
                basis=reason,
            )
    raw["review_indices"] = active if replies is None else []
    return raw


def failures(batches, prices, budget, *, reward=10, penalty=20):
    options = dict(prices=prices, budget=budget, reward=reward, penalty=penalty)
    out = omission.compare(batches, **options)
    missing = [
        i
        for i, b in enumerate(batches)
        if "false_alarm" not in b and b["wrong"] < b["n"]
    ]
    if missing and len(out["permitted"]) > 2:
        worst = [
            b
            if "false_alarm" in b
            else dict(b, false_alarm={k: b["n"] - b["wrong"] for k in prices})
            for b in batches
        ]
        adverse = omission.compare(worst, **options)
        out.update(
            mode="review",
            probe=None,
            missing_alarm_batches=missing,
            comparison={k: None for k in out["comparison"]},
            assumption="Unreported false alarms. Estimates below assume zero. Supply counts before using any recommendation.",
            adverse_estimates=adverse["estimates"],
        )
    return out


def development(plan, records, *, now, plan_pin, records_pin):
    result = adapter.compare(
        plan, records, now=now, plan_pin=plan_pin, records_pin=records_pin
    )
    if "comparisons" in result:
        for r in result["comparisons"].values():
            r["order_tested"] = "reordered" in r["variant_quality"]
            r["positive_quality_at_no_extra_cost"] = (
                r["quality_delta"] > 0 and r["cost_delta"] <= 0
            )
            if r["experiment"] and r["quality_delta"] <= 0:
                r.update(reason="no_quality_improvement", experiment=None)
            elif r["experiment"] == "repeat_from_clean_start" and not r["order_tested"]:
                r.update(reason="order_untested", experiment="counterbalance_prompts")
        if not any(r["experiment"] for r in result["comparisons"].values()):
            result["mode"] = "abstain"
    return result
