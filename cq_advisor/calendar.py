"""A small decision problem for testing transfer of the earlier intervention."""

from bisect import bisect_right
import re
from .plan import require
from .signal import check_note, OPEN, COMPLEX


def validate(case):
    require(
        type(case) is dict
        and set(case) == {"note", "labels", "meanings", "jobs", "budget"},
        "expected decision and schedule data",
    )
    check_note(case["note"])
    labels, desc = case["labels"], case["meanings"]
    require(
        type(labels) is list
        and len(labels) == 2
        and all(
            type(s) is str
            and re.fullmatch("[a-z]{3,12}", s)
            and s not in ("ask", "invalid")
            for s in labels
        )
        and labels[0] != labels[1],
        "two distinct single-word labels required",
    )
    require(
        type(desc) is list
        and len(desc) == 2
        and all(
            type(s) is str
            and s.isascii()
            and s.isprintable()
            and 4 <= len(s) <= 90
            and "<" not in s
            and ">" not in s
            for s in desc
        ),
        "two short definitions required",
    )
    require(type(case["budget"]) is int and 1 <= case["budget"] <= 40, "invalid budget")
    require(
        type(case["jobs"]) is list and 4 <= len(case["jobs"]) <= 12, "invalid job count"
    )
    for row in case["jobs"]:
        require(
            type(row) is list
            and len(row) == 5
            and all(type(x) is int for x in row)
            and 0 <= row[0] < row[1] <= 40
            and 1 <= row[2] <= 12
            and 0 <= row[3] <= 40
            and 0 <= row[4] <= 40,
            "invalid job",
        )


def tags(case):
    validate(case)
    return [
        word
        for word in case["labels"]
        if re.search(r"\b" + word + r"\b", case["note"].lower())
    ]


def literal(case):
    words = tags(case)
    return words[0] if len(words) == 1 else "ask"


def gate(case):
    """Same decision logic as signal.gate, using canonical labels as the glossary."""
    words = tags(case)
    s = case["note"].lower()
    complicated = re.search(COMPLEX, s)
    if re.search(OPEN, s) and not re.search(
        r"\b(?:now|finally|settled on|updated|current\w*|approved|replaced|changed|resolved|but)\b",
        s,
    ):
        return "ask"
    if complicated:
        return None
    if len(words) == 1:
        return words[0]
    if not words and re.search(
        r"\b(?:ideal|best|good|nice|plan|deliver|carry|choose|pick|check|test|better|optimal)\b",
        s,
    ):
        return "ask"
    return None


def solve(case, intent):
    """Budgeted interval scheduling. Each cell records benefit and a feasible set."""
    validate(case)
    if intent in ("ask", "invalid"):
        return dict(intent=intent, plan=None), 0
    require(intent in case["labels"], "unknown priority")
    k = 3 + case["labels"].index(intent)
    order = sorted(enumerate(case["jobs"]), key=lambda item: item[1][1])
    ends = [r[1] for _, r in order]
    bound = case["budget"]
    table = [[(0, ())] * (bound + 1)]
    for j, (index, row) in enumerate(order):
        start, _, fee = row[:3]
        earlier = table[bisect_right(ends, start, 0, j)]
        nxt = table[-1].copy()
        for amount in range(fee, bound + 1):
            earned, jobs = earlier[amount - fee]
            if earned + row[k] > nxt[amount][0]:
                nxt[amount] = (earned + row[k], jobs + (index,))
        table.append(nxt)
    return dict(intent=intent, plan=sorted(table[-1][-1][1])), len(table) * (bound + 1)
