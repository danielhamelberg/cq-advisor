"""Local arithmetic repair synthesis. Proposals only. Never executes supplied code."""

import ast
from collections import defaultdict
from functools import lru_cache
from itertools import product
from math import log2
from operator import add, sub, mul, floordiv
from .plan import label, require
from .repair import coordinate, parse, calculate

GRID = tuple(product(range(-20, 21), repeat=2))
MAX_MATCHES = 96
MODES = (
    "adaptive",
    "local",
    "corners",
    "uniform",
    "strict",
    "challenge",
    "guard",
    "local_challenge",
)


def _validate(case, observations):
    require(
        type(case) is dict
        and set(case) == {"name", "current", "price", "budget", "logs"},
        "expected name, current, price, budget, logs",
    )
    require(
        label(case["name"])
        and type(case["budget"]) is int
        and 0 <= case["budget"] <= 2
        and type(case["price"]) is int
        and 1 <= case["price"] <= 9,
        "invalid brief or limits",
    )
    require(
        type(case["logs"]) is list
        and 1 <= len(case["logs"]) <= 1681
        and type(observations) is list
        and len(observations) <= case["budget"],
        "invalid record count",
    )
    for row in case["logs"] + observations:
        require(
            type(row) is list
            and len(row) == 3
            and coordinate(row[0])
            and coordinate(row[1])
            and type(row[2]) is int,
            "expected signed integer observations",
        )
    code = case["current"].strip() if type(case["current"]) is str else ""
    root = parse(code)
    calculate(root, 0, 0)
    return code, root


def mutations(text, root):
    """Replace a subtree while retaining its context, including noncommuting operations."""
    yield text, 12
    for node in ast.walk(root):
        if not isinstance(node, ast.expr):
            continue
        if isinstance(node, ast.Name) and node.id not in {"x", "y"}:
            continue
        old = text[node.col_offset : node.end_col_offset]
        options = [
            ("x", 1),
            ("y", 1),
            ("-(" + old + ")", 2),
            ("abs(" + old + ")", 2),
            ("(" + old + ")+1", 2),
            ("(" + old + ")-1", 2),
        ]
        if isinstance(node, ast.Constant):
            options.extend(
                (str(n), 4 if abs(n - node.value) == 1 else 1) for n in range(21)
            )
        if isinstance(node, ast.Name):
            options.append(("x" if old == "y" else "y", 3))
        if isinstance(node, ast.Call) and len(node.args) == 1:
            options.append((ast.unparse(node.args[0]), 4))
        pair = None
        if isinstance(node, ast.Call) and len(node.args) == 2:
            pair = node.args
        if isinstance(node, ast.BinOp):
            pair = node.left, node.right
        if pair:
            a, b = ["(" + ast.unparse(n) + ")" for n in pair]
            options.extend(
                [
                    (a, 2),
                    (b, 2),
                    (f"min({a},{b})", 4),
                    (f"max({a},{b})", 4),
                    (a + "+" + b, 3),
                    (a + "-" + b, 3),
                    (b + "-" + a, 3),
                    (a + "*" + b, 3),
                    (f"abs({a}-{b})", 2),
                    (f"({a}+{b})//2", 2),
                ]
            )
        for replacement, prior in options:
            yield (
                text[: node.col_offset]
                + "("
                + replacement
                + ")"
                + text[node.end_col_offset :],
                prior,
            )


def library():
    for a, b in (("x", "y"), ("y", "x")):
        for f in (
            a,
            "-" + a,
            f"abs({a})",
            f"{a}*{a}",
            f"{a}-{b}",
            f"{a}+{b}",
            f"{a}*{b}",
            f"min({a},{b})",
            f"max({a},{b})",
            f"abs({a}-{b})",
            f"abs({a}+{b})",
            f"{a}+abs({b})",
            f"{a}-abs({b})",
            f"abs({a})-abs({b})",
        ):
            yield f, 1
        for n in range(1, 21):
            for f in (
                f"{a}+{n}",
                f"{a}-{n}",
                f"{a}*{n}",
                f"{a}//{n}",
                f"{a}*{n}+{b}",
                f"{a}*{n}-{b}",
                f"{a}//{n}+{b}",
            ):
                yield f, 1
    for a in ("x", "y", "x+y", "x-y", "y-x", "x*y"):
        for n in range(-20, 21):
            yield f"min({n},{a})", 1
            yield f"max({n},{a})", 1
            if n > 0:
                yield f"max(0,min({n},{a}))", 1
    for n in range(1, 21):
        for a in ("x+y", "x-y", "x*y"):
            yield f"({a})//{n}", 1
            yield f"({a}+{n - 1})//{n}", 1


@lru_cache(maxsize=1)
def public_trees():
    """Cache only the fixed public vocabulary. Never save a user expression or row."""
    return {expr: parse(expr) for expr, _ in library()}


def vector(node):
    """Vector interpreter only for already validated expressions on the public grid."""
    if isinstance(node, ast.Name):
        return tuple(p[node.id == "y"] for p in GRID)
    if isinstance(node, ast.Constant):
        return (node.value,) * len(GRID)
    if isinstance(node, ast.UnaryOp):
        return tuple(-v for v in vector(node.operand))
    if isinstance(node, ast.BinOp):
        fn = {ast.Add: add, ast.Sub: sub, ast.Mult: mul, ast.FloorDiv: floordiv}[
            type(node.op)
        ]
        return tuple(map(fn, vector(node.left), vector(node.right)))
    fn = {"min": min, "max": max, "abs": abs}[node.func.id]
    return tuple(map(fn, *(vector(a) for a in node.args)))


def models(text, root, observed, mode):
    trees = {} if mode in ("local", "local_challenge") else public_trees()
    candidates = dict.fromkeys(trees, 1)
    for expr, weight in mutations(text, root):
        candidates[expr] = max(weight, candidates.get(expr, 0))
    groups = {}
    matches = 0
    truncated = False
    for expr, w in sorted(
        candidates.items(), key=lambda item: (-item[1], len(item[0]), item[0])
    ):
        try:
            tree = trees.get(expr) or parse(expr)
            if any(calculate(tree, *p) != v for p, v in observed.items()):
                continue
        except ValueError:
            continue
        matches += 1
        values = vector(tree)
        if values not in groups:
            if len(groups) >= MAX_MATCHES:
                truncated = True
                break
            groups[values] = (expr, w if mode != "uniform" else 1)
    return groups, len(candidates), matches, truncated


def payoff(mass, top, mode):
    """Unnormalized payoff under the same commitment policy as the terminal step."""
    if top != mass and (mode == "strict" or 3 * top < 2 * mass):
        return 0
    return 2 * top - mass


def experiment(groups, seen, mode):
    # A perfect repair earns 100, a wrong repair loses 100. Defer earns zero.
    # This one-step estimate rewards both safe commits and meaningful splits.
    weights = [w for _, w in groups.values()]
    total = sum(weights)
    best = None
    for point, predictions in zip(GRID, zip(*groups), strict=True):
        if point in seen or len(set(predictions)) == 1:
            continue
        buckets = defaultdict(list)
        for v, w in zip(predictions, weights, strict=True):
            buckets[v].append(w)
        masses = [sum(row) for row in buckets.values()]
        utility = (
            sum(payoff(sum(row), max(row), mode) for row in buckets.values()) / total
        )
        bits = -sum((m / total) * log2(m / total) for m in masses)
        radius = sum(abs(n) for n in point)
        priority = (utility, round(bits, 10), radius)
        if mode in ("corners", "guard"):
            priority = (radius,)
        if best is None or priority > best[0]:
            best = (priority, point, utility, bits)
    return best


def challenge(values, observed):
    """Stress extrapolation beyond the log, then maximize nearest-example distance."""
    low, high = min(observed.values()), max(observed.values())
    unseen = [
        (max(low - v, v - high, 0), p)
        for p, v in zip(GRID, values, strict=True)
        if p not in observed
    ]
    if not unseen:
        return None
    extreme = max(gap for gap, _ in unseen)
    return max(
        (p for gap, p in unseen if gap == extreme),
        key=lambda p: min(abs(p[0] - x) + abs(p[1] - y) for x, y in observed),
    )


def propose(case, observations, *, mode="adaptive"):
    require(mode in MODES, "unknown synthesis strategy")
    text, root = _validate(case, observations)
    observed = {}
    report = dict(
        advisory_only=True,
        mode=mode,
        spent=len(observations) * case["price"],
        limitation="A match on visible examples is a hypothesis. Require independent behavioral checks.",
    )
    for x, y, v in case["logs"] + observations:
        if (x, y) in observed and observed[x, y] != v:
            return dict(report, action={"defer": True}, reason="contradictory records")
        observed[x, y] = v
    groups, generated, fits, truncated = models(
        text, root, dict(sorted(observed.items())), mode
    )
    report.update(
        generated=generated,
        matching_syntax_examined=fits,
        distinct_behaviors=len(groups),
        truncated=truncated,
        prior="relative edit weights, uncalibrated"
        if mode != "uniform"
        else "uniform behaviors",
    )
    if not groups:
        return dict(
            report,
            action={"defer": True},
            reason="no compatible program in search space",
        )
    winner, weight = max(groups.values(), key=lambda item: item[1])
    total = sum(w for _, w in groups.values())
    fraction = weight / total
    report["leading_weight_share"] = fraction
    if (
        len(groups) == 1
        and len(observations) < case["budget"]
        and mode in ("challenge", "guard", "local_challenge")
    ):
        point = challenge(next(iter(groups)), observed)
        if point is not None:
            return dict(
                report,
                action={"probe": list(point)},
                reason="stress a lone match outside the log",
                information_bits=0,
                estimated_one_step_margin=-case["price"],
                valuation="All retained programs agree. Unmodeled risk has no calibrated price.",
            )
    if len(groups) > 1 and len(observations) < case["budget"]:
        best = experiment(groups, observed, mode)
        if best:
            _, point, value, bits = best
            margin = 100 * (value - payoff(total, weight, mode) / total) - case["price"]
            report.update(
                information_bits=bits,
                estimated_one_step_margin=margin,
                valuation="Conditional on retained behaviors. Reopening a truncated search may change this.",
            )
            if (
                margin > 0
                or len(observations) + 1 < case["budget"]
                or mode in ("corners", "strict", "guard")
            ):
                return dict(
                    report,
                    action={"probe": list(point)},
                    reason="compare predicted behavior",
                )
    if truncated or not payoff(total, weight, mode):
        return dict(
            report, action={"defer": True}, reason="residual competing behaviors"
        )
    return dict(
        report, action={"patch": winner}, reason="provisional return expression"
    )


def actor(case, observations):
    return propose(case, observations)["action"]
