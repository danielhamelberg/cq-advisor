"""Decide whether an explicit priority is necessary for a two-benefit schedule."""

from bisect import bisect_right
from . import calendar
from .plan import require


def totals(case, plan):
    rows = [case["jobs"][i] for i in plan]
    return [sum(r[j] for r in rows) for j in (3, 4)]


def frontier(case, target):
    """For each prefix/budget retain the best second benefit per capped first benefit.

    No further benefit in the first metric is needed beyond target. Ties within
    that final bucket favor more first benefit, then lower fee. Compatible
    predecessors suffice because intervals are sorted by finish time.
    """
    jobs = sorted(enumerate(case["jobs"]), key=lambda pair: pair[1][1])
    ends = [row[1] for _, row in jobs]
    width = case["budget"] + 1
    table = [[{0: (0, 0, 0, ())} for _ in range(width)]]
    states = width
    transitions = 0
    for j, (i, row) in enumerate(jobs):
        start, _, fee, x, y = row
        prev = table[bisect_right(ends, start, 0, j)]
        nxt = []
        for budget in range(width):
            keep = table[-1][budget].copy()
            if fee <= budget:
                for a, b, minus_fee, path in prev[budget - fee].values():
                    transitions += 1
                    k = min(b + x, target)
                    option = (a + y, b + x, minus_fee - fee, path + (i,))
                    if k not in keep or option[:3] > keep[k][:3]:
                        keep[k] = option
            nxt.append(keep)
            states += len(keep)
        table.append(nxt)
    best = table[-1][-1][target]
    return sorted(best[3]), states, transitions


def propose(case, contract, tolerance=None, objective=None):
    calendar.validate(case)
    require(
        contract in ("outcome", "objective"),
        "state whether the priority itself is required",
    )
    if tolerance is None:
        tolerance = [0, 0]
    require(
        type(tolerance) is list
        and len(tolerance) == 2
        and all(type(t) is int and 0 <= t <= 480 for t in tolerance),
        "two permitted nonnegative integer shortfalls required",
    )
    labels = case["labels"]
    require(
        objective is None or objective in labels,
        "supply a confirmed priority or omit it",
    )
    plans = []
    states = 0
    for label in labels:
        action, count = calendar.solve(case, label)
        states += count
        plans.append(action["plan"])
    scores = [totals(case, p) for p in plans]
    maxima = [scores[i][i] for i in range(2)]
    minimum = [max(0, m - t) for m, t in zip(maxima, tolerance)]
    out = dict(
        advisory_only=True,
        contract=contract,
        objective=objective,
        labels=labels,
        maxima=maxima,
        minimum=minimum,
        tolerance=tolerance,
        individual=[
            dict(priority=name, plan=p, benefits=s)
            for name, p, s in zip(labels, plans, scores)
        ],
        baseline_states=states,
        extra_states=0,
        transitions=0,
        scope="Two supplied benefit columns. Limits apply only to a shared plan before the priority is known. A confirmed priority selects its own optimum. Check the actual goals and permitted shortfalls independently. No execution or permission.",
    )
    chosen = None
    if objective is not None:
        chosen = plans[labels.index(objective)]
        route = "confirmed_priority"
    elif contract == "objective":
        route = "explicit_priority_required"
    else:
        for i, s in enumerate(scores):
            if all(a >= b for a, b in zip(s, minimum)):
                chosen = plans[i]
                route = "individual_plan_suffices"
                break
        if chosen is None:
            option, n, t = frontier(case, minimum[0])
            out.update(extra_states=n, transitions=t)
            achieved = totals(case, option)
            if achieved[1] >= minimum[1]:
                route = "joint_search"
                chosen = option
            else:
                route = "incompatible_bounds"
                out["highest_second_given_first_floor"] = achieved[1]
                out["second_gap"] = minimum[1] - achieved[1]
    if chosen is None:
        return dict(
            out,
            mode="clarify",
            reason=route,
            plan=None,
            benefits=None,
            losses=None,
            question=f"Which benefit governs this schedule, {labels[0]} or {labels[1]}?",
        )
    benefits = totals(case, chosen)
    losses = [a - b for a, b in zip(maxima, benefits)]
    return dict(
        out,
        mode="conditional",
        reason=route,
        plan=chosen,
        benefits=benefits,
        losses=losses,
        fee=sum(case["jobs"][i][2] for i in chosen),
    )
