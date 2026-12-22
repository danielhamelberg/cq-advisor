"""Conditional portfolio proposals. Returns data only and never schedules work."""

from fractions import Fraction
from itertools import combinations
import re
from .plan import label, require

FRAMES = {"I": (1, False), "J": (1, True), "R": (2, False), "S": (2, True)}
FIELDS = ("cost", "impact", "reach")


def validate(case):
    require(
        type(case) is dict
        and set(case) == {"brief", "budget", "jobs", "requires", "excludes"},
        "invalid portfolio fields",
    )
    require(
        label(case["brief"])
        and type(case["budget"]) is int
        and 0 <= case["budget"] <= 10**7,
        "invalid brief or budget",
    )
    jobs = case["jobs"]
    require(
        type(jobs) is dict
        and 1 <= len(jobs) <= 14
        and set(jobs) == set("ABCDEFGHIJKLMN"[: len(jobs)]),
        "expected consecutive project letters starting at A",
    )
    for row in jobs.values():
        require(
            type(row) is list
            and len(row) == 3
            and all(type(v) is int and 0 <= v <= 10**6 for v in row)
            and row[0] > 0,
            "expected positive cost and two nonnegative scores",
        )
    for key in ("requires", "excludes"):
        pairs = case[key]
        require(type(pairs) is list and len(pairs) <= 182, "invalid edge count")
        for pair in pairs:
            require(
                type(pair) is list
                and len(pair) == 2
                and all(type(c) is str and c in jobs for c in pair)
                and pair[0] != pair[1],
                "invalid project pair",
            )
    return tuple(sorted(jobs))


def totals(case, chosen):
    return tuple(sum(case["jobs"][c][i] for c in chosen) for i in range(3))


def feasible(case, chosen, mandatory):
    return (
        (not mandatory or "A" in chosen)
        and all(a not in chosen or b in chosen for a, b in case["requires"])
        and all(a not in chosen or b not in chosen for a, b in case["excludes"])
        and sum(case["jobs"][c][0] for c in chosen) <= case["budget"]
    )


def closure(case, chosen):
    s = set(chosen)
    while True:
        t = s | {b for a, b in case["requires"] if a in s}
        if t == s:
            return frozenset(t)
        s = t


def greedy(case, names, index, mandatory):
    """Dependency-aware benefit per incremental cost, with a best-single fallback."""
    start = closure(case, ["A"] if mandatory else [])
    if not feasible(case, start, mandatory):
        return
    yield start
    base = start
    while True:
        options = []
        for c in names:
            if c in base:
                continue
            trial = closure(case, base | {c})
            if feasible(case, trial, mandatory):
                change = totals(case, trial - base)
                if base == start:
                    yield trial
                options.append(
                    (
                        Fraction(change[index], change[0]),
                        change[index],
                        -change[0],
                        c,
                        trial,
                    )
                )
        if not options:
            break
        base = max(options)[-1]
        yield base


def enumerate_plans(case, names, mandatory):
    for size in range(len(names) + 1):
        for subset in combinations(names, size):
            s = frozenset(subset)
            if feasible(case, s, mandatory):
                yield s


def propose(case, frame, *, method="exact"):
    names = validate(case)
    require(
        type(frame) is str
        and frame in (*FRAMES, "Q")
        and method in ("exact", "greedy"),
        "invalid frame or method",
    )
    out = dict(
        advisory_only=True,
        assumed_frame=frame,
        method=method,
        order="".join(names),
        limitation="Conditional on the host's reading of the brief and on complete additive constraints. No work authorized.",
    )
    if frame == "Q":
        return dict(
            out,
            mode="clarify",
            selection=None,
            question="Which outcome should be maximized, and is project A compulsory?",
        )
    index, mandatory = FRAMES[frame]
    out.update(metric=FIELDS[index], mandatory_A=mandatory)
    candidates = (
        enumerate_plans(case, names, mandatory)
        if method == "exact"
        else greedy(case, names, index, mandatory)
    )
    options = {s: totals(case, s) for s in candidates}
    if not options:
        return dict(
            out,
            mode="review",
            selection=None,
            reason="no feasible selection under the stated constraints",
        )

    def score(p):
        return (-options[p][index], options[p][0], sorted(p))

    def describe(p):
        return dict(projects=sorted(p), **dict(zip(FIELDS, options[p], strict=True)))

    ordered = sorted(options, key=score)
    winner = ordered[0]
    value = options[winner][index]
    out.update(
        mode="propose",
        selection=describe(winner),
        remaining=case["budget"] - options[winner][0],
        evaluated_feasible=len(options),
        equally_good=sum(v[index] == value for v in options.values()),
        alternatives=[describe(p) for p in ordered[1:4]],
    )
    if method == "exact":
        # Price the consequence of forcing one project into or out of this plan.
        flips = {}
        for c in names:
            other = next((p for p in ordered if (c in p) != (c in winner)), None)
            flips[c] = dict(
                action="omit" if c in winner else "add",
                opportunity_cost=None
                if other is None
                else value - options[other][index],
                feasible=other is not None,
            )
        out["single_change"] = flips
    return out


def answer(case, frame, method="exact"):
    """Compact representation for a bounded comparison. Clarification is explicit."""
    result = propose(case, frame, method=method)
    if result["selection"] is None:
        return "?" * len(result["order"])
    return "".join(
        "1" if c in result["selection"]["projects"] else "0" for c in result["order"]
    )


def lexical(brief):
    """Transparent baseline, deliberately ignorant of sentence structure."""
    words = re.findall(r"[a-z]+", brief.lower())
    goals = {
        "I": {
            "impact",
            "benefit",
            "depth",
            "severity",
            "intensity",
            "improvement",
            "outcomes",
        },
        "R": {
            "reach",
            "people",
            "breadth",
            "coverage",
            "residents",
            "headcount",
            "participants",
        },
    }
    labels = [k for w in words for k in goals if w in goals[k]]
    if not labels or any(
        w in words
        for w in ("unknown", "undecided", "unresolved", "contradictory", "unspecified")
    ):
        return "Q"
    mandatory = any(
        w in words
        for w in (
            "mandatory",
            "required",
            "compulsory",
            "must",
            "include",
            "obligation",
            "essential",
            "retain",
        )
    )
    if not mandatory:
        return labels[-1]
    return "J" if labels[-1] == "I" else "S"
