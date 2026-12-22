"""Choose probes for their expected change to the best supported decision."""

from fractions import Fraction
from math import isfinite


def same(x, y):
    """Apply the inclusive 2e-12 relative tolerance to the parsed numbers."""
    if x is None or y is None:
        return False
    if x == y:
        return True
    # Scaling both numbers to one denominator keeps large integer differences
    # and tiny float tolerances intact. Converting either to float can both
    # invent and erase a separating reading at the boundary.
    if type(x) is not int or type(y) is not int:
        nx, dx = x.as_integer_ratio()
        ny, dy = y.as_integer_ratio()
        x, y = nx * dy, ny * dx
    return abs(x - y) * 500_000_000_000 <= max(abs(x), abs(y))


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def amount(x):
    return type(x) in (float, int) and abs(x) <= 1.7976931348623157e308 and isfinite(x)


def compile_job(rows):
    """Prior mass belongs to a distinct behavior. An alias gives no extra vote."""
    require(type(rows) is list and 1 <= len(rows) <= 256)
    known = {}
    names = set()
    n = None
    for name, w, p in rows:
        require(
            type(name) is str
            and name.isprintable()
            and 0 < len(name) <= 60
            and name not in names
        )
        names.add(name)
        require(type(w) is int and 0 < w <= 1000000)
        require(
            type(p) is list
            and 1 <= len(p) <= 64
            and all(v is None or amount(v) for v in p)
        )
        n = n or len(p)
        require(n == len(p))
        key = tuple(p)
        if key not in known or w > known[key][0]:
            known[key] = (w, name)
    return sorted(((w, name, p) for p, (w, name) in known.items()), key=lambda x: -x[0])


def best_test(rows):
    possibilities = compile_job(rows)
    total = sum(w for w, k, p in possibilities)
    trials = []
    for col in range(len(possibilities[0][2])):
        gain = missing = 0
        # The initial highest-weight behavior stays correct whenever it was right.
        # An absent observation cannot eliminate any other candidate.
        for i, (w, _, v) in enumerate(possibilities):
            if v[col] is None:
                missing += w
            elif i and not any(same(v[col], u[col]) for _, _, u in possibilities[:i]):
                gain += w
        trials.append((gain, -missing, -col))
    gain, negmissing, negcol = max(trials)
    return dict(
        column=-negcol if gain else None,
        gain=str(Fraction(gain, total)),
        unavailable=str(Fraction(-negmissing, total)),
        behaviors=len(possibilities),
        baseline=possibilities[0][1],
    )


def allocate(reports, limit):
    require(type(limit) is int and 0 <= limit <= len(reports))
    priority = sorted(
        (i for i, r in enumerate(reports) if r["column"] is not None),
        key=lambda i: (
            -Fraction(reports[i]["gain"]),
            Fraction(reports[i]["unavailable"]),
            i,
        ),
    )
    return [(i, reports[i]["column"]) for i in priority[:limit]]
