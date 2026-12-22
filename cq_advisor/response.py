"""Infer a bounded discrete response law and recommend an affordable measurement."""

from collections import defaultdict
from functools import lru_cache
from itertools import product
from math import log2
from .plan import label, require

GRID = tuple(product(range(9), repeat=2))
LIMIT = 2048


@lru_cache(maxsize=2)
def shapes(wide):
    """Fixed basis library. Contains no measured data."""
    basic = {"x": lambda x, t: x, "x*t": lambda x, t: x * t}
    for k in range(1, 8):
        basic[f"x*min(t,{k})"] = lambda x, t, k=k: x * min(t, k)
        basic[f"x*max(0,t-{k})"] = lambda x, t, k=k: x * max(0, t - k)
        basic[f"x*I(t>={k})"] = lambda x, t, k=k: x * int(t >= k)
    if wide:
        basic.update(
            {
                "x*x": lambda x, t: x * x,
                "x*x*t": lambda x, t: x * x * t,
                "x*t*t": lambda x, t: x * t * t,
                "min(x,t)": min,
                "max(x,t)": max,
                "abs(x-t)": lambda x, t: abs(x - t),
            }
        )
        for k in range(1, 9):
            basic[f"min(x,{k})"] = lambda x, t, k=k: min(x, k)
            basic[f"min(x,{k})*t"] = lambda x, t, k=k: min(x, k) * t
            basic[f"max(0,x-{k})*t"] = lambda x, t, k=k: max(0, x - k) * t
            basic[f"max(0,x+t-{k})"] = lambda x, t, k=k: max(0, x + t - k)
            basic[f"floor(x*t/{k})"] = lambda x, t, k=k: x * t // k
            basic[f"x*(t mod {k})"] = lambda x, t, k=k: x * (t % k)
        for k in range(1, 33):
            basic[f"min(x*t,{k})"] = lambda x, t, k=k: min(x * t, k)
    return tuple((name, tuple(fn(x, t) for x, t in GRID)) for name, fn in basic.items())


def compatible(rows, wide):
    """Fit offset, integer drift and scale. Use differences to solve scale when possible."""
    i, y = rows[0]
    t = i % 9
    groups = {}
    for name, basis in shapes(wide):
        b = basis[i]
        pivot = next(((j, v) for j, v in rows if basis[j] != b), None)
        for drift in range(-3, 4):
            scales = range(-5, 6)
            if pivot:
                j, v = pivot
                q, r = divmod(v - y - drift * (j % 9 - t), basis[j] - b)
                if r or abs(q) > 5:
                    continue
                scales = (q,)
            for scale in scales:
                offset = y - drift * t - scale * b
                if any(
                    offset + drift * (u % 9) + scale * basis[u] != w for u, w in rows
                ):
                    continue
                grid = tuple(
                    offset + drift * (u % 9) + scale * z for u, z in enumerate(basis)
                )
                groups.setdefault(
                    grid, dict(offset=offset, drift=drift, scale=scale, basis=name)
                )
                if len(groups) > LIMIT:
                    return groups, True
    return groups, False


def choose(grids, menu, budget, steps, method):
    """Use integer expected utility numerators. A unique behavior pays 100."""
    n = len(grids)
    best = None
    for i, cost in sorted(menu.items()):
        if cost > budget:
            continue
        parts = defaultdict(list)
        for g in grids:
            parts[g[i]].append(g)
        if len(parts) < 2:
            continue
        bits = -sum((len(p) / n) * log2(len(p) / n) for p in parts.values())
        gain = 100 * sum(len(p) == 1 for p in parts.values()) - cost * n
        follow = []
        if steps > 1 and method == "adaptive":
            rest = {j: v for j, v in menu.items() if j != i}
            for v, p in parts.items():
                if len(p) > 1:
                    more = choose(p, rest, budget - cost, steps - 1, method)
                    if more:
                        gain += more[1]
                        follow.append(
                            dict(if_reading=v, probe=list(divmod(more[2], 9)))
                        )
        key = (gain, -cost, round(bits, 10), -i)
        if method == "entropy":
            key = (round(bits / cost, 10), -cost, -i)
        if best is None or key > best[0]:
            best = (key, gain, i, bits, follow)
    if best and (method == "entropy" or best[1] > 0):
        return best
    return None


def check(row):
    require(
        type(row) is list
        and len(row) == 3
        and all(type(v) is int for v in row)
        and all(0 <= v <= 8 for v in row[:2])
        and abs(row[2]) <= 10**9,
        "invalid discrete response row",
    )
    return 9 * row[0] + row[1], row[2]


def propose(case, observations, *, method="adaptive", wide=True):
    require(
        type(case) is dict
        and set(case) == {"name", "logs", "menu", "budget"}
        and label(case["name"])
        and type(case["budget"]) is int
        and 0 <= case["budget"] <= 18,
        "invalid response case",
    )
    require(
        type(case["logs"]) is list
        and 1 <= len(case["logs"]) <= 128
        and type(case["menu"]) is list
        and len(case["menu"]) <= 12
        and type(observations) is list
        and len(observations) <= 2,
        "invalid history or menu",
    )
    require(
        type(wide) is bool and method in ("adaptive", "myopic", "entropy"),
        "unknown search",
    )
    menu = {}
    for row in case["menu"]:
        i, cost = check(row)
        require(i not in menu and 1 <= cost <= 9, "duplicate or mispriced measurement")
        menu[i] = cost
    values = {}
    spent = 0
    conflict = False
    for k, row in enumerate(case["logs"] + observations):
        i, y = check(row)
        if k >= len(case["logs"]):
            require(i in menu, "unoffered or repeated measurement")
            spent += menu[i]
        menu.pop(i, None)
        if i in values and values[i] != y:
            conflict = True
        values[i] = y
    require(spent <= case["budget"], "budget exceeded")
    report = dict(
        advisory_only=True,
        spent=spent,
        method=method,
        wide=wide,
        action={"defer": True},
        scope="Additive drift plus one basis response on the 9 by 9 grid. Equal weights on distinct retained behaviors.",
    )
    if conflict:
        return dict(report, reason="contradictory records")
    groups, overflow = compatible(sorted(values.items()), wide)
    report.update(behaviors=len(groups), truncated=overflow)
    if overflow or not groups:
        return dict(report, reason="search limit" if overflow else "no compatible law")
    if len(groups) == 1:
        grid, model = next(iter(groups.items()))
        return dict(
            report,
            action={"predictions": list(grid)},
            hypothesis=model,
            reason="unique within the specified library",
        )
    if len(observations) < 2:
        best = choose(
            list(groups), menu, case["budget"] - spent, 2 - len(observations), method
        )
        if best:
            _, gain, i, bits, nexts = best
            return dict(
                report,
                action={"probe": list(divmod(i, 9))},
                reason="distinguish competing forecasts",
                price=menu[i],
                information_bits=bits,
                expected_net_points=gain / len(groups),
                contingencies=nexts,
            )
    return dict(report, reason="no positive resolving strategy found within limits")


def progressive(case, observations, *, strategy="challenge"):
    """Widen a failed search. Optionally try to falsify a unique basic law."""
    require(strategy in ("restart", "challenge", "veto"), "invalid escalation strategy")
    basic = propose(case, observations, wide=False)
    if (
        "probe" in basic["action"]
        or "predictions" not in basic["action"]
        and basic.get("behaviors")
        and not basic.get("truncated")
    ):
        return dict(basic, strategy=strategy)
    if not basic.get("behaviors") or basic.get("truncated"):
        return dict(propose(case, observations, wide=True), strategy=strategy)
    if strategy == "restart":
        return dict(basic, strategy=strategy)
    broad = propose(case, observations, wide=True)
    if strategy == "veto":
        return dict(broad, strategy=strategy)
    info = dict(
        basic,
        strategy=strategy,
        broad_behaviors=broad.get("behaviors"),
        broad_truncated=broad.get("truncated"),
        warning="The smaller library can give a false unique match. Require independent tests.",
    )
    if len(observations) == 2 or "predictions" in broad["action"]:
        return info
    rows = sorted((9 * x + t, y) for x, t, y in case["logs"] + observations)
    groups, truncated = compatible(rows, True)
    if truncated:
        return dict(
            info, action={"defer": True}, reason="challenger search exceeded limit"
        )
    used = {u for u, _ in rows}
    forecast = basic["action"]["predictions"]
    options = []
    for x, t, cost in case["menu"]:
        u = 9 * x + t
        if u not in used and cost <= case["budget"] - basic["spent"]:
            split = sum(g[u] != forecast[u] for g in groups)
            if split:
                options.append((split / cost, split, -cost, x, t))
    if not options:
        return info
    _, count, charge, x, t = max(options)
    return dict(
        info,
        action={"probe": [x, t]},
        price=-charge,
        rivals_disagree=count,
        basic_prediction=forecast[9 * x + t],
        reason="challenge a single explanation at low cost",
    )
