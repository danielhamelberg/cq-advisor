"""Two-stage numerical patch advice. Input text is interpreted as bounded data only."""

import ast
import re
from .plan import advise, label, require

OPTIONS = ("K", "A", "B")
TESTS = ("X", "Y", "Z")


def coordinate(n):
    return type(n) is int and -20 <= n <= 20


def parse(expr):
    require(
        type(expr) is str
        and 0 < len(expr) <= 96
        and re.fullmatch(r"[a-z0-9 ,()+*/-]+", expr),
        "expected short arithmetic expression",
    )
    try:
        tree = ast.parse(expr.strip(), mode="eval").body
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise ValueError("invalid arithmetic syntax") from exc
    require(sum(1 for _ in ast.walk(tree)) <= 80, "expression too complex")
    return tree


def calculate(node, x, y):
    match node:
        case ast.Name(id=name) if name in ("x", "y"):
            return x if name == "x" else y
        case ast.Constant(value=n) if coordinate(n):
            return n
        case ast.UnaryOp(op=ast.USub(), operand=a):
            return -calculate(a, x, y)
        case ast.BinOp(left=a, op=op, right=b):
            if isinstance(op, ast.FloorDiv):
                require(
                    isinstance(b, ast.Constant) and coordinate(b.value) and b.value > 0,
                    "expected positive literal divisor",
                )
                return calculate(a, x, y) // b.value
            require(isinstance(op, (ast.Add, ast.Sub, ast.Mult)), "invalid operator")
            u, v = calculate(a, x, y), calculate(b, x, y)
            if isinstance(op, ast.Add):
                return u + v
            if isinstance(op, ast.Sub):
                return u - v
            return u * v
        case ast.Call(func=ast.Name(id=name), args=args, keywords=[]) if name in (
            "min",
            "max",
            "abs",
        ):
            require(
                len(args) == (1 if name == "abs" else 2), "unexpected function arity"
            )
            fn = {"min": min, "max": max, "abs": abs}[name]
            return fn(*(calculate(a, x, y) for a in args))
        case _:
            raise ValueError("unsupported expression")


def calc(expr, x, y):
    require(coordinate(x) and coordinate(y), "integer coordinates must lie in [-20,20]")
    return calculate(parse(expr), x, y)


def validate(case):
    require(
        type(case) is dict and set(case) == {"name", "code", "logs", "tests", "hint"},
        "invalid repair case fields",
    )
    require(
        label(case["name"]) and case["hint"] in OPTIONS,
        "invalid name or untrusted hint",
    )
    code = case["code"]
    require(
        type(code) is dict and set(code) == set(OPTIONS), "need K,A,B implementations"
    )
    require(
        type(case["logs"]) is list and 1 <= len(case["logs"]) <= 32, "invalid log count"
    )
    probes = case["tests"]
    require(type(probes) is dict and set(probes) == set(TESTS), "need X,Y,Z tests")
    for row in [*case["logs"], *probes.values()]:
        require(
            type(row) is list
            and len(row) == 3
            and coordinate(row[0])
            and coordinate(row[1])
            and type(row[2]) is int,
            "expected two coordinates and one integer",
        )
    for row in probes.values():
        require(1 <= row[2] <= 9, "test prices must be integers between 1 and 9")
    return {k: parse(code[k]) for k in OPTIONS}


def analyze(case, test=None, value=None, *, method="advisor"):
    """Suggest one test or a terminal edit. Sender's hint is never evidence."""
    require(method in ("advisor", "cheap"), "unknown selection method")
    require(
        (test in (None, "S") and value is None)
        or (test in TESTS and type(value) is int),
        "need one reading for a selected test",
    )
    code = validate(case)
    logs = list(case["logs"])
    probes = case["tests"]
    if test in TESTS:
        logs.append([*probes[test][:2], value])
    bad = {
        k: [i for i, (x, y, v) in enumerate(logs) if calculate(tree, x, y) != v]
        for k, tree in code.items()
    }
    survivors = [k for k in OPTIONS if not bad[k]]
    out = dict(
        advisory_only=True,
        method=method,
        matching=survivors,
        rejected_rows=bad,
        hint_consistent=case["hint"] in survivors,
        spent=probes[test][2] if test in TESTS else 0,
        stage="test" if test is None else "submit",
        advice="S" if test is None else "D",
        limitation="Only the listed alternatives and actual readings are checked. Hidden behavior may differ.",
    )
    if not survivors:
        return dict(
            out, reason="no compatible candidate, revisit logs and patch coverage"
        )
    if len(survivors) == 1:
        if test is not None:
            out["advice"] = survivors[0]
        return dict(out, reason="single visible match")
    if test is not None:
        return dict(out, reason="multiple matches after observation budget")
    # Forecast the public tests from the code. No ground truth is supplied.
    predictions = {
        t: {k: str(calculate(code[k], *probes[t][:2])) for k in survivors}
        for t in TESTS
    }
    out["predictions"] = predictions
    if method == "cheap":
        choices = [
            (probes[t][2], t)
            for t, row in predictions.items()
            if len(set(row.values())) > 1
        ]
        return dict(
            out,
            advice=min(choices)[1] if choices else "S",
            reason="lowest priced separating test",
        )
    # One call is permitted. A guess has zero decision credit under ambiguity.
    world = dict(
        objective="select a supported return expression",
        metric="support less price",
        target="one candidate matching all observed rows",
        budget=0.09,
        prior=dict.fromkeys(survivors, 1 / len(survivors)),
        decisions={a: {b: int(b == a) for b in survivors} for a in survivors},
        probes={
            t: dict(cost=probes[t][2] / 100, predictions=row)
            for t, row in predictions.items()
        },
    )
    result = advise(world, depth=1, objective_mode="agreement", shortlist=True)
    return dict(
        out,
        advice=result["probe"] or "S",
        ranking=result["ranking"],
        reason=result["reason"],
        assumption="uniform prior over surviving listed programs",
    )


def actor(case, test=None, value=None):
    return analyze(case, test, value)["advice"]


def cheap(case, test=None, value=None):
    return analyze(case, test, value, method="cheap")["advice"]
