"""Exact per-challenger calculation under an additive score and a source count cap."""

import re


def require(cond):
    if not cond:
        raise ValueError("invalid stress request")


def ident(x):
    return type(x) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", x)


def normalize(rows, width):
    result = []
    for row in rows:
        require(
            type(row) is list
            and len(row) == width
            and all(type(x) is int and abs(x) <= 10**9 for x in row)
        )
        if row not in result:
            result.append(row)
    return result


def analyze(p, normal, extra, cap):
    """For each rival maximize relative advantage first within each row, then across rows."""
    n = len(normal)
    width = len(normal[0][0])
    worst = [(0, p, None, None)] * (n + 1)
    for j in range(width):
        if j == p:
            continue
        base = 0
        increments = []
        selected = []
        for i, (before, after) in enumerate(zip(normal, extra, strict=True)):
            usual = [r[j] - r[p] for r in before]
            gain = max(usual)
            base += gain
            selected.append(usual.index(gain))
            if after:
                surprise = [r[j] - r[p] for r in after]
                upside = max(surprise) - gain
                if upside > 0:
                    increments.append((-upside, i, surprise.index(max(surprise))))
        increments.sort()
        value = base
        for k in range(n + 1):
            if 0 < k <= len(increments):
                value -= increments[k - 1][0]
            prev = worst[k]
            if value > prev[0] or value == prev[0] and j < prev[1]:
                worst[k] = (value, j, selected, increments)
    first = next((k for k, w in enumerate(worst) if w[1] != p), None)
    strict = next((k for k, w in enumerate(worst) if w[0] > 0), None)

    def witness(k):
        if k is None or worst[k][1] == p:
            return None
        advantage, rival, usual, gains = worst[k]
        swaps = {i: h for _, i, h in gains[:k]}
        world = [
            extra[i][swaps[i]] if i in swaps else normal[i][h]
            for i, h in enumerate(usual)
        ]
        scores = [sum(col) for col in zip(*world, strict=True)]
        require(
            scores.index(max(scores)) == rival
            and scores[rival] - scores[p] == advantage
            and len(swaps) <= k
        )
        return dict(
            winner=rival,
            exceptional=sorted(swaps),
            values=world,
            scores=scores,
            loss=advantage,
        )

    return dict(
        plan_stable=worst[cap][1] == p,
        value_preserved=worst[cap][0] == 0,
        maximum_loss=worst[cap][0],
        first_change=first,
        first_loss=strict,
        first_witness=witness(first),
        within_limit=witness(cap),
        loss_curve=[m[0] for m in worst],
    )


def advise(d):
    require(
        type(d) is dict
        and set(d)
        == {"scope", "current", "reviewed", "limit", "plans", "proposal", "sources"}
    )
    require(
        ident(d["scope"]) and all(type(d[k]) is bool for k in ("current", "reviewed"))
    )
    names = d["plans"]
    require(
        type(names) is list
        and 1 <= len(names) <= 64
        and all(ident(v) for v in names)
        and len(set(names)) == len(names)
    )
    require(ident(d["proposal"]) and d["proposal"] in names)
    items = d["sources"]
    require(
        type(items) is list
        and 1 <= len(items) <= 64
        and type(d["limit"]) is int
        and 0 <= d["limit"] <= len(items)
    )
    ids = []
    normal = []
    extra = []
    for r in items:
        require(
            type(r) is dict
            and set(r) == {"id", "ordinary", "exceptional"}
            and ident(r["id"])
            and r["id"] not in ids
        )
        ids.append(r["id"])
        require(
            type(r["ordinary"]) is list
            and 1 <= len(r["ordinary"]) <= 16
            and type(r["exceptional"]) is list
            and len(r["exceptional"]) <= 32
        )
        normal.append(normalize(r["ordinary"], len(names)))
        extra.append(
            [v for v in normalize(r["exceptional"], len(names)) if v not in normal[-1]]
        )
    result = dict(authority=False, advisory_only=True, mode="review", conditional=True)
    if not d["reviewed"] or not d["current"]:
        return dict(result, reason="unreviewed_or_stale")
    a = analyze(names.index(d["proposal"]), normal, extra, d["limit"])
    for key in ("first_witness", "within_limit"):
        r = a[key]
        if r is not None:
            r["winner"] = names[r["winner"]]
            r["exceptional"] = [ids[i] for i in r["exceptional"]]
            r["values"] = dict(zip(ids, r["values"], strict=True))
    return dict(
        result,
        mode="unchanged" if a["plan_stable"] else "challenge",
        proposal=d["proposal"],
        limit=d["limit"],
        **a,
    )
