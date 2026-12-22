"""Learn from all completed groups without buying any hypothetical service result."""

from dataclasses import dataclass
from .engine import plan, costs, require, fee

OPTIONS = ("individual", "fixed", "pair", "four", "five")
RULES = {
    "recent": (4, 5),
    "lock": (4, 5),
    "last": (1, 5),
    "long": (16, 5),
    "all": (0, 5),
    "three": (4, 3),
    "two": (4, 2),
}


@dataclass(frozen=True)
class Account:
    groups: int = 0
    saved: int = 0
    peak: int = 0
    recent: tuple = ()
    totals: tuple = ()


def capacity(state, rule, unit, allowance=16):
    reserve = state.peak // 2 if rule == "lock" else 0
    return 3 * (8 + unit) + allowance + state.saved - reserve


def pick(rule, pairs, unit, state, *, allowance=16):
    require(rule in RULES and type(unit) is int and 0 <= unit <= 64)
    require(
        len(pairs) == 3
        and all(
            type(p) is type(f) is int and 0 <= f <= p < 100 and p > 0 for p, f in pairs
        )
    )
    if state.groups < 2:
        return "individual"
    budget = capacity(state, rule, unit, allowance)
    eligible = []
    for j, key in enumerate(OPTIONS[: RULES[rule][1]]):
        worst = max(costs(plan(pairs, key), unit))
        if worst <= budget:
            eligible.append((state.totals[j], worst, j))
    require(eligible)
    return OPTIONS[min(eligible)[-1]]


def learn(rule, pairs, unit, state, truth, events, *, allowance=16):
    require(type(truth) is int and 0 <= truth < 8)
    width, n = RULES[rule]
    actual = sum(fee(m, unit) for m, _ in events)
    require(actual <= capacity(state, rule, unit, allowance))
    saved = state.saved + 3 * (8 + unit) - actual
    record = tuple(costs(plan(pairs, a), unit)[truth] for a in OPTIONS[:n])
    discard = state.recent[0] if width and len(state.recent) == width else (0,) * n
    totals = tuple(
        s + v - x
        for s, v, x in zip(state.totals or (0,) * n, record, discard, strict=True)
    )
    window = (*state.recent, record)[-width:] if width else ()
    return Account(state.groups + 1, saved, max(saved, state.peak), window, totals)
