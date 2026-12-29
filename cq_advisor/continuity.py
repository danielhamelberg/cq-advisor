"""In-process reuse of eligibility masks over complete, externally retained logs.

No cache data comes from the request body. Each opaque handle is useful only
within this Python process. The caller must retain and authenticate the log.
"""

from weakref import WeakKeyDictionary
from .plan import label, validate, require
from .session import fingerprint


class _Handle:
    __slots__ = ("__weakref__",)


_cache = WeakKeyDictionary()


def _natural(z):
    return type(z) is int and z >= 0


def update(case, events, *, cache=None, now=0, context=None):
    """Apply a complete snapshot of archived evidence. No purchases or spending.

    Reconstruct the intersection after each change. Retractions can restore worlds.
    The returned cache must be held by the trusted calling application, never by
    a model. No claim is made about a hostile Python caller in the same process.
    """
    base = dict(
        advisory_only=True,
        mode="review",
        decision=None,
        survivors=[],
        cache=None,
        evaluations=0,
        active=0,
        expired=0,
        reused=0,
    )
    try:
        validate(case, deterministic=True)
        require(
            type(context) is dict
            and set(context) == {"revision", "provenance", "assumptions"}
            and all(label(v) for v in context.values()),
            "declare revision, provenance and assumptions",
        )
        require(
            type(events) is list and len(events) <= 128 and _natural(now),
            "invalid archive or clock",
        )
        binding = fingerprint(case, context)
        base["case_id"] = binding
        sources = set()
        records = []
        for r in events:
            require(
                type(r) is dict
                and set(r) == {"source", "probe", "value", "expires", "case_id"}
                and all(label(r[k]) for k in ("source", "probe", "value", "case_id"))
                and _natural(r["expires"]),
                "incomplete receipt",
            )
            require(r["case_id"] == binding, "revalidate changed evidence context")
            source = r["source"].strip()
            require(source not in sources, "duplicate source")
            sources.add(source)
            require(
                r["probe"] in case["probes"]
                and case["probes"][r["probe"]].get("eligible", True),
                "unknown or excluded probe",
            )
            if r["expires"] <= now:
                base["expired"] += 1
                continue
            records.append((source, r["probe"], r["value"], r["expires"]))
    except (ValueError, TypeError, OverflowError, RecursionError) as err:
        return dict(base, reason=str(err))
    entry = _cache.get(cache) if type(cache) is _Handle else None
    old = entry[1] if entry and entry[0] == binding else {}
    new = {}
    worlds = sorted(case["prior"])
    intersection = (1 << len(worlds)) - 1
    for row in records:
        _, key, value, _ = row
        if row in old:
            mask = old[row]
            base["reused"] += 1
        else:
            predictions = case["probes"][key]["predictions"]
            mask = sum(1 << j for j, w in enumerate(worlds) if predictions[w] == value)
            base["evaluations"] += len(worlds)
        intersection &= mask
        new[row] = mask
    survivors = [w for j, w in enumerate(worlds) if intersection & (1 << j)]
    handle = _Handle()
    _cache[handle] = (binding, new)
    base.update(survivors=survivors, cache=handle, active=len(records))
    if not survivors:
        return dict(base, reason="contradiction across current records and predictions")
    decisions = case["decisions"]
    maxima = {w: max(r[w] for r in decisions.values()) for w in survivors}
    common = [
        a for a, r in decisions.items() if all(r[w] == maxima[w] for w in survivors)
    ]
    if not common:
        return dict(base, mode="defer", reason="different actions still required")
    return dict(
        base,
        mode="decide",
        decision=min(common),
        reason="common optimum under retained evidence",
    )
