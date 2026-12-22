"""Score, reconcile and challenge compatible name assignments."""

from functools import lru_cache
import re


def require(ok):
    if not ok:
        raise ValueError("invalid input")


def terms(text):
    parts = re.sub("([a-z0-9])([A-Z])", r"\1 \2", text)
    return set(re.findall("[a-z]+|[0-9]+", parts.lower()))


def score(text, name):
    a = terms(name)
    b = terms(text)
    word = 90 * len(a & b) // max(1, len(a))

    def chunks(t):
        return {
            s[i : i + 3] for w in t for s in [" " + w + " "] for i in range(len(s) - 2)
        }

    left, right = chunks(a), chunks(b)
    near = 40 * len(left & right) // max(1, len(left))
    literal = bool(
        re.search(
            r"(?<![A-Za-z0-9])" + re.escape(name) + r"(?![A-Za-z0-9])", text, re.I
        )
    )
    return word + near + 55 * int(literal)


def matrix(task, answers=None):
    rows, menu = task["rows"], task["menu"]
    if answers is None:
        answers = [None] * len(rows)
    require(len(answers) == len(rows) == len(menu))
    return [
        {
            j: score(v["text"], u["name"]) + 90 * (answers[i] == u["name"])
            for j, u in enumerate(menu)
            if v["kind"] == u["kind"]
        }
        for i, v in enumerate(rows)
    ]


def solve(scores, confirmed=(), sensitivity=False):
    """Prefix and suffix dynamic programming, including a best rival per forced link."""
    n = len(scores)
    require(1 <= n <= 12)
    pins = dict(confirmed)
    require(
        len(pins) == len(confirmed)
        and len(set(pins.values())) == len(pins)
        and all(0 <= i < n and j in scores[i] for i, j in pins.items())
    )
    if pins:
        scores = [
            {
                j: s
                for j, s in row.items()
                if (pins[i] == j if i in pins else j not in pins.values())
            }
            for i, row in enumerate(scores)
        ]

    def improve(old, new):
        return (
            new
            if old is None or new[0] > old[0] or new[0] == old[0] and new[1] < old[1]
            else old
        )

    @lru_cache(None)
    def tail(mask):
        i = mask.bit_count()
        if i == n:
            return 0, ()
        best = None
        for j, s in scores[i].items():
            if mask >> j & 1:
                continue
            rest = tail(mask | 1 << j)
            if rest is not None:
                best = improve(best, (s + rest[0], (j,) + rest[1]))
        return best

    best = tail(0)
    require(best is not None)
    if not sensitivity:
        return best
    forced = {}
    level = {0: (0, ())}
    for i, opts in enumerate(scores):
        nxt = {}
        for mask, (before, prefix) in level.items():
            for j, s in opts.items():
                if mask >> j & 1:
                    continue
                more = mask | 1 << j
                rest = tail(more)
                if rest is None:
                    continue
                edge = (before + s, prefix + (j,))
                nxt[more] = improve(nxt.get(more), edge)
                candidate = (edge[0] + rest[0], edge[1] + rest[1])
                forced[i, j] = improve(forced.get((i, j)), candidate)
        level = nxt
    return best, forced


def weakest(scores, limit):
    def margin(i):
        best = sorted(scores[i].values(), reverse=True)
        return best[0] - best[1]

    return sorted(
        (i for i in range(len(scores)) if len(scores[i]) > 1),
        key=lambda i: (margin(i), i),
    )[:limit]


def recommend(scores, limit):
    (base, current), alternatives = solve(scores, sensitivity=True)
    rivals = {}
    for value, plan in alternatives.values():
        if plan == current:
            continue
        changed = tuple(i for i, j in enumerate(plan) if current[i] != j)
        rivals[plan] = (
            changed,
            len(changed) * max(1, 1048576 >> ((base - value) // 30)),
        )
    questions = []
    residual = list(rivals.values())
    while residual and len(questions) < limit:
        votes = [
            sum(w for where, w in residual if i in where) for i in range(len(scores))
        ]
        which = votes.index(max(votes))
        questions.append(which)
        residual = [(where, w) for where, w in residual if which not in where]
    return questions
