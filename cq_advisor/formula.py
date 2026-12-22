"""An exact calculator for short variable-only proposals. No code execution."""

import ast
from fractions import Fraction
import re
from .plan import require

LETTERS = "ABCDEFGHIJKL"


def calculate(text, inputs):
    require(
        type(inputs) is dict
        and 1 <= len(inputs) <= 12
        and all(
            type(k) is str
            and len(k) == 1
            and k in LETTERS
            and type(v) is int
            and abs(v) <= 1000000
            for k, v in inputs.items()
        ),
        "need integer inputs named A to L",
    )
    require(
        type(text) is str
        and 0 < len(text) <= 96
        and re.fullmatch(r"[A-L10()+*/-]+", text)
        and "**" not in text
        and all(v == "100" for v in re.findall(r"[0-9]+", text)),
        "unsupported expression",
    )
    try:
        tree = ast.parse(text, mode="eval").body
    except (ValueError, SyntaxError, RecursionError) as exc:
        raise ValueError("invalid expression") from exc
    require(sum(1 for _ in ast.walk(tree)) <= 64, "expression too long")
    used = set()

    def visit(t):
        if isinstance(t, ast.Name) and t.id in inputs:
            used.add(t.id)
            return Fraction(inputs[t.id])
        if isinstance(t, ast.Constant) and t.value == 100:
            return Fraction(100)
        require(isinstance(t, ast.BinOp), "unsupported term")
        x, y = visit(t.left), visit(t.right)
        if isinstance(t.op, ast.Add):
            return x + y
        if isinstance(t.op, ast.Sub):
            return x - y
        if isinstance(t.op, ast.Mult):
            return x * y
        require(y != 0, "division by zero")
        if isinstance(t.op, ast.Div):
            return x / y
        require(isinstance(t.op, ast.FloorDiv), "unsupported operator")
        return Fraction(x // y)

    result = visit(tree)
    require(used, "at least one variable required")
    return result, sorted(used)
