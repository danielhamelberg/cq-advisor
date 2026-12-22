"""Distill a small optional-intervention rule from paired public records.
No execution, attestation, publication, automatic application or file I/O.
"""

from .plan import require

METHODS = ("advisor", "empirical", "length")


def number(x):
    return type(x) is int and abs(x) <= 10**9


def check_features(row):
    require(
        type(row) is list and 1 <= len(row) <= 8 and all(number(x) for x in row),
        "bounded prior features required",
    )


def check_rule(rule, size):
    require(
        type(rule) is dict and rule.get("width") == size and type(rule["width"]) is int,
        "feature schema changed",
    )
    op = rule.get("op")
    if op in ("always", "never"):
        require(set(rule) == {"op", "width"}, "unexpected fields")
        return
    require(
        op in ("at_least", "at_most")
        and set(rule) == {"op", "width", "field", "cut"}
        and number(rule["cut"])
        and number(rule["field"])
        and 0 <= rule["field"] < size,
        "unsupported split",
    )


def _match(rule, vector):
    op = rule["op"]
    if op in ("always", "never"):
        return op == "always"
    x = vector[rule["field"]]
    return x >= rule["cut"] if op == "at_least" else x <= rule["cut"]


def consider(rule, vector):
    check_features(vector)
    check_rule(rule, len(vector))
    return _match(rule, vector)


def learn(groups, fee, method="advisor"):
    """Maximize mean gain or the worst gain remaining after deleting one origin.
    Equal sizes make total and mean rank identically. Count every evaluated candidate.
    """
    require(method in METHODS, "unknown search")
    require(number(fee) and fee >= 0, "bounded fee required")
    require(
        type(groups) is list
        and 2 <= len(groups) <= 16
        and all(type(g) is list and 1 <= len(g) <= 64 for g in groups)
        and len({len(g) for g in groups}) == 1,
        "balanced source groups required",
    )
    width = None
    for group in groups:
        for record in group:
            require(
                type(record) is dict
                and set(record) == {"seen", "delta"}
                and number(record["delta"]),
                "paired outcome required",
            )
            check_features(record["seen"])
            if width is None:
                width = len(record["seen"])
            require(len(record["seen"]) == width, "inconsistent features")

    def options():
        yield dict(width=width, op="never")
        yield dict(width=width, op="always")
        for field in range(1 if method == "length" else width):
            values = sorted({row["seen"][field] for g in groups for row in g})
            for cut in values:
                for op in ("at_least", "at_most"):
                    yield dict(width=width, op=op, field=field, cut=cut)

    best = None
    evaluated = 0
    for rule in options():
        evaluated += 1
        bought = 0
        changes = []
        for group in groups:
            net = 0
            for row in group:
                if _match(rule, row["seen"]):
                    net += row["delta"] - fee
                    bought += 1
            changes.append(net)
        total = sum(changes)
        floor = total - max(changes)
        key = (floor if method == "advisor" else total, total, -bought)
        if best is None or key > best[0]:
            best = (
                key,
                dict(
                    rule=rule,
                    group_changes=changes,
                    extra_calls=bought,
                    net=total,
                    worst_remaining=floor,
                ),
            )
    n = sum(map(len, groups))
    return dict(
        **best[1],
        candidate_count=evaluated,
        record_reads=evaluated * n,
        search_feature_reads=n * (1 if method == "length" else width),
        n=n,
    )
