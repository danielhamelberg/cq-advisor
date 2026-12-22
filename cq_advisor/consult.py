"""Price optional generation with paired development evidence. No dispatch."""

from decimal import Decimal
from fractions import Fraction as F
import re
import hashlib
import json

LIMIT = 10**9


def ratio(number):
    """Render a bounded, internally computed fraction without losing digits.

    Thousands of distinct group sizes can give the mean a denominator with
    more than 4,300 digits. Decimal(int) is exact and leaves the process-wide
    integer conversion limit in place for untrusted input.
    """
    top = str(Decimal(number.numerator))
    if number.denominator == 1:
        return top
    return top + "/" + str(Decimal(number.denominator))


def require(test):
    if not test:
        raise ValueError("invalid consultation record")


def integer(x, minimum=0, maximum=LIMIT):
    require(type(x) is int and minimum <= x <= maximum)
    return x


def code(x):
    require(type(x) is str and re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,79}", x))
    return x


def shape(d, keys):
    require(type(d) is dict and set(d) == set(keys.split()))


def advise(request):
    shape(
        request,
        "version scope reviewed current complete unit_value loss_price shift_bps history history_share_bps overhead reserve budget max_calls batches",
    )
    d = request
    scope = code(d["scope"])
    require(integer(d["version"]) == 1)
    for k in ("reviewed", "current", "complete"):
        require(type(d[k]) is bool)
    value = integer(d["unit_value"], 1)
    loss = integer(d["loss_price"], 1)
    shift = F(integer(d["shift_bps"], 0, 10000), 10000)
    share = F(integer(d["history_share_bps"], 0, 10000), 10000)
    overhead = integer(d["overhead"])
    reserve = integer(d["reserve"], 1)
    budget = integer(d["budget"], 0, 10**12)
    slots = min(integer(d["max_calls"], 0, 256), budget // reserve)
    rows = d["history"]
    jobs = d["batches"]
    require(
        type(rows) is list
        and len(rows) <= 4096
        and type(jobs) is list
        and 1 <= len(jobs) <= 256
    )
    seen = {}
    groups = {}
    spent = 0
    duplicates = 0
    conflict = False
    mismatch = False
    for r in rows:
        shape(r, "id source scope possible gain loss acquisition verified")
        key = code(r["id"])
        src = code(r["source"])
        mismatch |= code(r["scope"]) != scope
        n = integer(r["possible"], 1, 10**6)
        g = integer(r["gain"], 0, n)
        h = integer(r["loss"], 0, n - g)
        cost = integer(r["acquisition"])
        require(type(r["verified"]) is bool)
        mismatch |= not r["verified"]
        if key in seen:
            duplicates += 1
            conflict |= seen[key] != r
            continue
        seen[key] = r
        spent += cost
        sums = groups.setdefault(src, [0, 0, 0])
        sums[0] += n
        sums[1] += g
        sums[2] += h
    identifiers = set()
    for b in jobs:
        shape(b, "id source possible estimate")
        key = code(b["id"])
        code(b["source"])
        require(key not in identifiers and key not in seen)
        identifiers.add(key)
        integer(b["possible"], 0, 10**6)
        integer(b["estimate"], 0, reserve)
    setup = spent * share + overhead
    base = dict(
        advisory_only=True,
        provisional=True,
        authority=False,
        selected=[],
        reserved=0,
        scope=scope,
        request_sha256=hashlib.sha256(
            json.dumps(request, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest(),
        source_count=len(groups),
        unique_receipts=len(seen),
        duplicates=duplicates,
        acquisition=spent if not conflict else None,
        charged_setup=str(setup) if not conflict else None,
        capacity=slots,
    )

    def stop(mode, reason):
        return dict(base, mode=mode, reason=reason)

    if conflict:
        return stop("review", "conflicting_receipts")
    if mismatch or not all(d[k] for k in ("reviewed", "current", "complete")):
        return stop("review", "evidence_not_current_or_comparable")
    if not any(j["possible"] for j in jobs):
        return stop("inactive", "nothing_can_change")
    if not slots:
        return stop("inactive", "no_affordable_slot")
    if not any(b["possible"] and b["source"] not in groups for b in jobs):
        return stop("review", "no_fresh_source")
    ceiling = sum(
        sorted(
            (
                max(0, b["possible"] * value - b["estimate"])
                for b in jobs
                if b["source"] not in groups
            ),
            reverse=True,
        )[:slots]
    )
    base["optimistic_net"] = str(ceiling - setup)
    if ceiling <= setup:
        return stop("inactive", "even_perfect_gain_too_small_at_estimated_price")
    if len(groups) < 3:
        return stop("unresolved", "insufficient_sources")
    rates = {s: F(g * value - h * loss, n) for s, (n, g, h) in sorted(groups.items())}
    total = sum(rates.values())
    mean = total / len(rates)
    # The smallest equal-weight mean after one omission drops the largest rate.
    robust = (total - max(rates.values())) / (len(rates) - 1)
    stressed = (1 - shift) * robust - shift * loss
    base.update(
        source_values={s: str(v) for s, v in rates.items()},
        mean=ratio(mean),
        drop_one=ratio(robust),
        stressed=ratio(stressed),
    )
    scores = []
    feasible = []
    # Keep one denominator for comparisons and sorting. Cross-multiplying two
    # large fractions for every pair would dominate the work on long archives.
    den = stressed.denominator
    for i, b in enumerate(jobs):
        n = b["possible"]
        net = n * stressed.numerator - b["estimate"] * den
        skip = (
            "fixed"
            if not n
            else "known_source"
            if b["source"] in groups
            else "nonpositive"
            if net <= 0
            else None
        )
        if not skip:
            feasible.append((net, i))
        scores.append(dict(id=b["id"], net=ratio(F(net, den)), reason=skip or "capacity"))
    chosen = sorted(feasible, key=lambda r: (-r[0], r[1]))[:slots]
    gain = F(sum(x for x, _ in chosen), den) - setup
    base.update(batches=scores, projected_net=ratio(gain))
    if gain <= 0:
        for x, i in chosen:
            scores[i]["reason"] = "setup"
        return stop("inactive", "no_positive_margin")
    for x, i in chosen:
        scores[i]["reason"] = "consider"
    return dict(
        base,
        mode="consider",
        reason="positive_stressed_margin",
        selected=[jobs[i]["id"] for _, i in chosen],
        reserved=len(chosen) * reserve,
        estimated=sum(jobs[i]["estimate"] for _, i in chosen),
    )
