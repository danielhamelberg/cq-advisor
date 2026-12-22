"""Clarification and measurement as distinct, optionally ordered purchases."""

from fractions import Fraction
from functools import lru_cache
from typing import NamedTuple
from unicodedata import normalize
from .course import checked, pin
from .interface import _receipts
from .plan import require


def names(row, lo, hi):
    return (
        type(row) is list
        and lo <= len(row) <= hi
        and all(
            type(v) is str and v.isprintable() and v.strip() == v and 1 <= len(v) <= 50
            for v in row
        )
        and len(set(normalize("NFC", v.casefold()) for v in row)) == len(row)
    )


def integer(x, a, b):
    return type(x) is int and a <= x <= b


class Report(NamedTuple):
    net: int
    questions: int
    spend: int
    measurements: int
    resolved: int
    worst: int
    tree: dict


def score(r):
    return (r.net, -r.questions, -r.spend, -r.worst, -r.measurements)


def compare(
    goals,
    situations,
    weights,
    accepted,
    evidence,
    ask,
    budget,
    reward,
    contract,
    max_facts=1,
    require_resolution=False,
):
    require(
        integer(max_facts, 0, 5) and type(require_resolution) is bool,
        "choose a measurement limit from zero to five and a boolean resolution requirement",
    )
    require(
        names(goals, 2, 4) and names(situations, 2, 6),
        "distinct goals and operating situations required",
    )
    g, s = len(goals), len(situations)
    for matrix in (weights, accepted):
        require(
            type(matrix) is list
            and len(matrix) == g
            and all(type(row) is list and len(row) == s for row in matrix),
            "one row per goal and column per situation",
        )
    require(
        all(integer(x, 1, 100) for row in weights for x in row),
        "use positive joint weights up to 100",
    )
    require(
        all(names(a, 1, 5) for row in accepted for a in row),
        "supply acceptable actions for every pair",
    )
    canonical = {}
    for row in accepted:
        for cell in row:
            for a in cell:
                k = normalize("NFC", a.casefold())
                require(canonical.setdefault(k, a) == a, "ambiguous spelling of action")
    require(
        ask is None or integer(ask, 1, 100),
        "positive clarification fee or null required",
    )
    require(
        integer(reward, 1, 100) and integer(budget, 0, 200),
        "integer reward and budget required",
    )
    require(
        contract in ("plan", "intent", "first"),
        "state whether the goal is required and when",
    )
    require(
        type(evidence) is list and len(evidence) <= 5,
        "at most five eligible evidence sources",
    )
    for e in evidence:
        require(
            type(e) is dict
            and set(e) == {"name", "signals", "fee"}
            and integer(e["fee"], 1, 100)
            and type(e["signals"]) is list
            and len(e["signals"]) == s
            and all(integer(v, 0, 1) for v in e["signals"]),
            "expected eligible binary probes with fees",
        )
    require(names([e["name"] for e in evidence], 0, 5), "distinct test names required")
    cells = tuple((a, b) for a in range(g) for b in range(s))

    def mass(pool):
        return sum(weights[a][b] for a, b in pool)

    @lru_cache(maxsize=None)
    def visit(pool, credit, confirmed, measured):
        count = mass(pool)
        options = []
        shared = set.intersection(*(set(accepted[a][b]) for a, b in pool))
        action = min(shared) if shared and (confirmed or contract == "plan") else None
        resolved = count if action is not None else 0
        options.append(
            Report(resolved * reward, 0, 0, 0, resolved, 0, {"action": action})
        )
        if action is not None:
            return options

        def buy(i, fee, parts):
            if fee > credit or not all(parts):
                return
            asking = i is None
            children = [
                max(
                    visit(
                        group,
                        credit - fee,
                        confirmed or asking,
                        measured + int(not asking),
                    ),
                    key=lambda x: (x.resolved if require_resolution else 0, score(x)),
                )
                for group in parts
            ]
            spent = fee * count + sum(x.spend for x in children)
            hits = sum(x.resolved for x in children)
            if require_resolution and hits != count:
                return
            node = {"ask": True} if asking else {"test": i}
            node["then"] = [x.tree for x in children]
            options.append(
                Report(
                    hits * reward - spent,
                    count * asking + sum(x.questions for x in children),
                    spent,
                    count * (not asking) + sum(x.measurements for x in children),
                    hits,
                    fee + max(x.worst for x in children),
                    node,
                )
            )

        if not confirmed and ask is not None:
            buy(None, ask, [tuple(t for t in pool if t[0] == a) for a in range(g)])
        # Already purchased probes are constant on the current cell set.
        if measured < max_facts and (confirmed or contract != "first"):
            for i, probe in enumerate(evidence):
                buy(
                    i,
                    probe["fee"],
                    [
                        tuple(t for t in pool if probe["signals"][t[1]] == bit)
                        for bit in (0, 1)
                    ],
                )
        return options

    try:
        rows = visit(cells, budget, False, 0)
        if require_resolution and any(r.resolved for r in rows):
            rows = [r for r in rows if r.resolved]
        return sorted(rows, key=score, reverse=True), mass(cells)
    finally:
        visit.cache_clear()


def solve(**case):
    return compare(**case)[0][0].tree


def advise(history=None, **case):
    if history is None:
        history = []
    _receipts(history, 6, 200)
    rows, total = compare(**case)
    best = rows[0]
    tree = best.tree
    paid = 0
    confirmed = None
    for i, event in enumerate(history):
        require("then" in tree, "plan has stopped")
        if "ask" in tree:
            checked("joint", case, history[:i], tree, event, {"goal"})
            require(event["goal"] in case["goals"], "reply outside modeled goals")
            confirmed = event["goal"]
            index = case["goals"].index(confirmed)
            paid += case["ask"]
        else:
            checked("joint", case, history[:i], tree, event, {"test", "reading"})
            require(
                integer(event["test"], 0, 4)
                and event["test"] == tree["test"]
                and integer(event["reading"], 0, 1),
                "unexpected purchase or reading",
            )
            index = event["reading"]
            paid += case["evidence"][tree["test"]]["fee"]
        tree = tree["then"][index]
    out = dict(
        advisory_only=True,
        spent=paid,
        remaining=case["budget"] - paid,
        confirmed_goal=confirmed,
        max_facts=case.get("max_facts", 1),
        require_resolution=case.get("require_resolution", False),
        original_plan=best.tree,
        alternatives=[
            dict(
                start={k: v for k, v in x.tree.items() if k != "then"},
                net_fraction=str(Fraction(x.net, total)),
                expected_net=x.net / total,
                expected_spend=x.spend / total,
                resolution_probability=x.resolved / total,
                question_probability=x.questions / total,
                expected_measurements=x.measurements / total,
                maximum_spend=x.worst,
            )
            for x in rows
        ],
        scope="One clarification at most and up to max_facts measurements. Initial forecasts assume positive weight for every pair and a common success reward. Maximizing net can reduce resolution. Check assumptions independently. No execution or user contact authorized.",
    )
    if "action" in tree:
        return dict(
            out,
            mode="conditional" if tree["action"] is not None else "unresolved",
            action=tree["action"],
        )
    out["plan_pin"] = pin("joint", case, history, tree)
    if "ask" in tree:
        return dict(out, mode="clarify", goals=case["goals"], fee=case["ask"])
    probe = case["evidence"][tree["test"]]
    return dict(
        out,
        mode="experiment",
        test=tree["test"],
        name=probe["name"],
        fee=probe["fee"],
        predictions=probe["signals"],
    )
