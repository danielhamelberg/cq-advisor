"""Keep a queued backup unless its success is incompatible with a current report."""

from fractions import Fraction
from .engine import advise


def protect(d, backup):
    """Consider only the already allocated job. Never increase its price."""
    result = advise(d)
    if result["status"] != "suggest":
        return result
    meta = {
        k: result[k]
        for k in (
            "scope",
            "objective",
            "provisional",
            "authority",
            "spent",
            "remaining",
            "attempts_left",
        )
    }

    def hold(reason):
        return dict(meta, status="hold", reason=reason)

    if len(d["history"]) != 1 or backup not in d["options"]:
        return hold("missing_queue_entry")
    r = d["history"][0]
    if backup == r["action"] or not any(w["answer"] == backup for w in d["worlds"]):
        return hold("unsupported_backup")
    price = d["fees"][d["options"].index(backup)]
    if price > result["remaining"]:
        return hold("unfunded_backup")
    rows = [result, *result["alternatives"]]
    original = next(x for x in rows if x["action"] == backup)
    if Fraction(original["first_hit"]) > 0:
        if Fraction(original["net"]) <= 0:
            return hold("review_existing_cost")
        pick = original
        reason = "retain"
    else:
        if r["result"] == "@expired":
            return hold("no_live_refutation")
        fees = dict(zip(d["options"], d["fees"], strict=True))
        pick = next(
            (x for x in rows if fees[x["action"]] <= price and Fraction(x["net"]) > 0),
            None,
        )
        if pick is None:
            return hold("no_affordable_replacement")
        reason = "refuted"
    return dict(
        meta,
        status="suggest",
        reason=reason,
        backup=backup,
        action=pick["action"],
        fee=d["fees"][d["options"].index(pick["action"])],
        net=pick["net"],
        overall_hit=pick["overall_hit"],
    )
