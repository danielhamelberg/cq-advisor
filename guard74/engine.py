"""Choose a frozen inquiry plan using only a completed history and current estimates."""

from dataclasses import dataclass
from functools import lru_cache
from .fast import choice

MODES = (
    "individual",
    "fixed",
    "patch",
    "pair",
    "drift",
    "bank0",
    "bank8",
    "bank16",
    "bank32",
    "simple",
    "protect",
    "unlocked",
    "blind",
)
RULES = {
    "bank0": 0,
    "bank8": 8,
    "bank16": 16,
    "bank32": 32,
    "simple": 16,
    "protect": 16,
    "unlocked": 16,
    "blind": 16,
}
TRACK = ("drift", "simple", "protect", "unlocked", "blind")


def require(ok):
    if not ok:
        raise ValueError("invalid verification history")


def singles(left, passed):
    if not left:
        return passed
    x = left & -left
    return (x, singles(left ^ x, passed), singles(left ^ x, passed | x))


INDIVIDUAL = singles(7, 0)
FIXED = (7, (1, singles(6, 0), (2, singles(4, 1), 3)), 7)


@lru_cache(maxsize=256)
def plan(pairs, which):
    if which == "individual":
        return INDIVIDUAL
    if which == "fixed":
        return FIXED
    if which == "pair":
        i, j, k = sorted(
            range(3), key=lambda j: (pairs[j][1], pairs[j][0]), reverse=True
        )
        a, b, c = 1 << i, 1 << j, 1 << k
        return (a | b, (a, singles(b | c, 0), singles(c, a)), singles(c, a | b))
    require(which in ("five", "four"))
    return choice(pairs, which)


def fee(mask, unit):
    return 8 + mask.bit_count() * unit


def trace(tree, truth):
    events = []
    while type(tree) is tuple:
        mask, no, yes = tree
        bit = (truth & mask) == mask
        events.append((mask, bit))
        tree = yes if bit else no
    require(tree == truth and len(events) <= 5)
    return tuple(events)


@lru_cache(maxsize=2048)
def costs(tree, unit):
    return tuple(sum(fee(m, unit) for m, _ in trace(tree, v)) for v in range(8))


@dataclass(frozen=True)
class State:
    groups: int = 0
    saved: int = 0
    peak: int = 0
    recent: tuple = ()


def reserve(mode, state):
    return state.peak // 2 if mode in ("protect", "blind") else 0


def choose(mode, pairs, unit, state, *, allowance=None):
    require(mode in MODES and type(unit) is int and 0 <= unit <= 64)
    require(
        len(pairs) == 3
        and all(
            type(p) is type(f) is int and 0 <= f <= p < 100 and p > 0 for p, f in pairs
        )
    )
    if mode in ("individual", "fixed", "pair", "patch"):
        return "five" if mode == "patch" else mode
    if mode in TRACK:
        if mode in ("protect", "unlocked", "blind") and state.groups < 2:
            return "individual"
        if state.recent and sum(state.recent) <= 0:
            return "individual"
        if mode == "drift":
            return "five"
    u = 0 if mode == "blind" else unit
    bonus = RULES[mode] if allowance is None else min(allowance, RULES[mode])
    room = 3 * (8 + u) + bonus + state.saved - reserve(mode, state)
    for name in ("fixed",) if mode == "simple" else ("five", "four"):
        if max(costs(plan(pairs, name), u)) <= room:
            return name
    return "individual"


def advance(mode, pairs, unit, state, truth, events):
    require(type(truth) is int and 0 <= truth < 8)
    u = 0 if mode == "blind" else unit
    base = 3 * (8 + u)
    recent = state.recent
    if mode in TRACK:
        name = "fixed" if mode == "simple" else "five"
        delta = base - costs(plan(pairs, name), u)[truth]
        recent = (*recent[-3:], delta)
    saved = state.saved + base - sum(fee(m, u) for m, _ in events)
    return State(state.groups + 1, saved, max(saved, state.peak), recent)


def reset():
    costs.cache_clear()
    plan.cache_clear()
