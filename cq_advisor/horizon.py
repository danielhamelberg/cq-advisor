"""Plan across a short queue with a common hidden regime. No host or file access."""

from fractions import Fraction as F
from functools import lru_cache
from math import gcd, log2
import re


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(n, lo=0, hi=1000):
    return type(n) is int and lo <= n <= hi


def name(v):
    return type(v) is str and re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]{0,39}", v)


def validate(objective, metric, target, budget, prior, jobs):
    require(
        all(
            type(s) is str and s.isprintable() and 0 < len(s.strip()) <= 1024
            for s in (objective, metric, target)
        ),
        "state objective, metric and target",
    )
    require(number(budget), "invalid budget")
    require(
        type(prior) is dict
        and 1 <= len(prior) <= 8
        and all(name(k) and number(v, 1, 10000) for k, v in prior.items()),
        "need integer prior weights",
    )
    require(
        type(jobs) is list and 1 <= len(jobs) <= 8, "one to eight ordered jobs required"
    )
    for menu in jobs:
        require(
            type(menu) is dict and 1 <= len(menu) <= 6 and "unchanged" in menu,
            "include a free unchanged option",
        )
        for a, row in menu.items():
            require(
                name(a)
                and type(row) is dict
                and {"price", "gross"} <= row.keys() <= {"price", "gross", "yes"}
                and number(row["price"]),
                "invalid choice or price",
            )
            for key, lo, hi in (("gross", -10000, 10000), ("yes", 0, 100)):
                if key in row:
                    require(
                        type(row[key]) is dict
                        and row[key].keys() == prior.keys()
                        and all(number(x, lo, hi) for x in row[key].values()),
                        "invalid return or likelihood row",
                    )
        require(
            menu["unchanged"]["price"] == 0 and "yes" not in menu["unchanged"],
            "unchanged must be free without a signal",
        )


def normalize(weights):
    d = gcd(*weights)
    return tuple(n // d for n in weights)


def entropy(weights):
    total = sum(weights)
    return -sum(x / total * log2(x / total) for x in weights if x)


def solve(objective, metric, target, budget, prior, jobs, history=()):
    """Max expected net return with an observable signal and hard path budget."""
    validate(objective, metric, target, budget, prior, jobs)
    require(
        type(history) in (tuple, list) and len(history) <= len(jobs), "invalid history"
    )
    worlds = tuple(sorted(prior))
    w = normalize(tuple(prior[k] for k in worlds))

    def mean(row, weights):
        return (
            F(sum(x * row["gross"][k] for k, x in zip(worlds, weights)), sum(weights))
            - row["price"]
        )

    def branches(row, weights):
        if "yes" not in row:
            return [(None, F(1), weights)]
        out = []
        for flag in ("yes", "no"):
            mass = tuple(
                n * (row["yes"][k] if flag == "yes" else 100 - row["yes"][k])
                for n, k in zip(weights, worlds)
            )
            if sum(mass):
                out.append((flag, F(sum(mass), 100 * sum(weights)), normalize(mass)))
        return out

    used = set()
    left = budget
    for i, rec in enumerate(history):
        require(
            type(rec) is dict
            and set(rec) == {"choice", "signal", "source"}
            and name(rec["choice"])
            and rec["choice"] in jobs[i]
            and rec["signal"] in (None, "yes", "no"),
            "unexpected observation",
        )
        source = rec["source"]
        require(
            type(source) is str
            and source.isprintable()
            and 0 < len(source.strip()) <= 256
            and source.strip().casefold() not in used,
            "distinct external observation receipts required",
        )
        used.add(source.strip().casefold())
        row = jobs[i][rec["choice"]]
        left -= row["price"]
        require(left >= 0, "history exceeds shared budget")
        options = {outcome: nxt for outcome, p, nxt in branches(row, w)}
        require(
            rec["signal"] in options,
            "missing or impossible observation, check forecasts",
        )
        w = options[rec["signal"]]
    result = dict(
        advisory_only=True,
        objective=objective,
        metric=metric,
        target=target,
        assumption="One persistent regime and conditionally independent signals. Returns are forecasts. No approval or automatic reuse.",
        job_index=len(history),
        remaining=left,
        spent=budget - left,
        posterior={k: n / sum(w) for k, n in zip(worlds, w)},
    )
    if len(history) == len(jobs):
        return dict(result, mode="done", choice=None)

    def preferred(scores, i):
        return min(
            scores, key=lambda a: (-scores[a], jobs[i][a]["price"], a != "unchanged", a)
        )

    def future(i, b, weights, row, adaptive):
        if adaptive and "yes" in row:
            return sum(
                p * opt(i + 1, b, nxt, True)[0] for _, p, nxt in branches(row, weights)
            )
        return opt(i + 1, b, weights, adaptive)[0]

    @lru_cache(maxsize=None)
    def opt(i, b, weights, adaptive):
        # Both plans may optimize resource placement. Only one can condition
        # future choices on newly received evidence.
        require(
            opt.cache_info().misses <= 20000, "search limit reached, shorten the queue"
        )
        if i == len(jobs):
            return F(0), None
        scores = {
            a: mean(row, weights) + future(i, b - row["price"], weights, row, adaptive)
            for a, row in jobs[i].items()
            if row["price"] <= b
        }
        key = preferred(scores, i)
        return scores[key], key

    i = len(history)
    try:
        optimum, choice = opt(i, left, w, True)
        blind, static = opt(i, left, w, False)
        bound = sum(
            F(n, sum(w)) * opt(i, left, tuple(int(j == k) for j in worlds), False)[0]
            for k, n in zip(worlds, w)
            if n
        )
        baseline = mean(jobs[i]["unchanged"], w)
        later = opt(i + 1, left, w, True)[0]
        now = {}
        choices = {}
        for a, row in sorted(jobs[i].items()):
            b = left - row["price"]
            if b < 0:
                continue
            now[a] = mean(row, w)
            ignore = opt(i + 1, b, w, True)[0]
            learn = future(i, b, w, row, True)
            information = entropy(w) - sum(
                float(p) * entropy(nxt) for _, p, nxt in branches(row, w)
            )
            choices[a] = dict(
                price=row["price"],
                current_net=float(now[a]),
                signal_bits=max(0.0, information),
                future_signal_value=float(learn - ignore),
                budget_opportunity_cost=float(later - ignore),
                change_from_unchanged=float(now[a] - baseline + learn - later),
                expected_net=float(now[a] + learn),
                optimal=now[a] + learn == optimum,
                follow_up=[
                    dict(
                        signal=o,
                        probability=float(p),
                        choice=opt(i + 1, b, nxt, True)[1],
                    )
                    for o, p, nxt in branches(row, w)
                ],
            )
        return dict(
            result,
            mode="inactive"
            if choice == "unchanged"
            else "experiment"
            if "yes" in jobs[i][choice]
            else "conditional",
            choice=choice,
            greedy_choice=preferred(now, i),
            static_choice=static,
            expected_net=float(optimum),
            net_fraction=str(optimum),
            no_learning_net=float(blind),
            information_premium=float(optimum - blind),
            perfect_regime_bound=float(bound),
            choices=choices,
            states=opt.cache_info().misses,
        )
    finally:
        opt.cache_clear()
