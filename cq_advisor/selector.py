"""Render the subset of a migration that still requires external judgment."""

import re
from .migrate import FIELDS, OPS, reduce_rows
from .plan import require

LABELS = dict(
    zip(
        OPS,
        (
            "as supplied",
            "uppercase",
            "lowercase",
            "reversed",
            "first character",
            "last character",
        ),
    )
)


def describe(term, names):
    return names[FIELDS.index(term[0])] + " " + LABELS[term[1]]


def menu(names, source, revision, records, reverse=False):
    require(
        type(names) is list
        and len(names) == 5
        and all(type(n) is str and re.fullmatch("[a-z]{1,32}", n) for n in names)
        and len(set(names)) == 5
        and type(reverse) is bool,
        "five unique lowercase field names required",
    )
    sets, matched = reduce_rows(source, revision, records)
    if not matched or any(not s or len(s) > 9 for s in sets):
        return None
    options = [s[::-1] if reverse else s for s in sets]
    positions = []
    lines = []
    for j, g in enumerate(options):
        if len(g) == 1:
            line = describe(g[0], names) + " (fixed)"
        else:
            positions.append(j)
            line = " or ".join(
                f"{i + 1} {describe(term, names)}" for i, term in enumerate(g)
            )
        lines.append(f"Output {j + 1}: " + line)
    return dict(options=options, positions=positions, lines=lines)


def choose(view, digits):
    if view is None or type(digits) is not str or len(digits) != len(view["positions"]):
        return None
    picked = [opts[0] for opts in view["options"]]
    for j, d in zip(view["positions"], digits):
        if d not in "123456789" or int(d) > len(view["options"][j]):
            return None
        picked[j] = view["options"][j][int(d) - 1]
    return "".join(picked)
