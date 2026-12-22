"""Construct small synthetic batches to identify a stable, typed key order.

All conclusions are conditional on a caller-supplied sorting contract. This
module does no database access and never evaluates a supplied expression.
"""

from functools import lru_cache
from itertools import permutations, product, combinations
import re
from .plan import require

_VALUES = (0, 1, 2, None)
ROWS = tuple(product(_VALUES, repeat=3))
INDEX = {v: i for i, v in enumerate(ROWS)}
SPECS = tuple(
    tuple((i, *style) for i, style in zip(p, settings, strict=True))
    for n in (1, 2, 3)
    for p in permutations(range(3), n)
    for settings in product(tuple(product((False, True), repeat=2)), repeat=n)
)
FULL = (1 << len(SPECS)) - 1
PAIRS = tuple(combinations(range(5), 2))


def _relation(a, b):
    # 1/2 mean left/right null, 3/4 mean smaller/larger numeric value.
    return 0 if a == b else 1 if a is None else 2 if b is None else 3 if a < b else 4


def _flips(differences):
    bits = 0
    for ordinal, spec in enumerate(SPECS):
        for k, descending, last in spec:
            item = differences[k]
            if item:
                if (False, last, not last, descending, not descending)[item]:
                    bits |= 1 << ordinal
                break
    return bits


@lru_cache(maxsize=1)
def matrix():
    # The 4,096 pairs reduce to 125 types of comparison. A 1 bit indicates a
    # stable inversion of two input positions, preserving omitted-key ties.
    signatures = {s: _flips(s) for s in product(range(5), repeat=3)}
    return tuple(
        tuple(signatures[tuple(map(_relation, x, y))] for y in ROWS) for x in ROWS
    )


def indices(mask):
    while mask:
        bit = mask & -mask
        yield bit.bit_length() - 1
        mask ^= bit


def descriptions(mask):
    return [[list(key) for key in SPECS[i]] for i in indices(mask)]


def render(spec):
    """Fixed identifiers only. Caller ensures a unique original ordinal i."""
    items = [
        f"{'abc'[k]} {'DESC' if desc else 'ASC'} NULLS {'LAST' if last else 'FIRST'}"
        for k, desc, last in spec
    ]
    return "ORDER BY " + ", ".join(items + ["i ASC"])


def row_ids(rows):
    require(
        type(rows) is list
        and len(rows) == 5
        and all(
            type(r) is list
            and len(r) == 3
            and all(v is None or type(v) is int and 0 <= v <= 2 for v in r)
            for r in rows
        ),
        "five three-column rows required",
    )
    return tuple(INDEX[tuple(row)] for row in rows)


def update(live, ids, order):
    require(
        type(order) is list
        and len(order) == 5
        and all(type(x) is int for x in order)
        and sorted(order) == list(range(5)),
        "expected output permutation of input indices",
    )
    pos = [order.index(i) for i in range(5)]
    grid = matrix()
    for i, j in PAIRS:
        invert = grid[ids[i]][ids[j]]
        live &= invert if pos[i] > pos[j] else ~invert
    return live


def _split(parts, cut):
    result = []
    for group in parts:
        yes = group & cut
        if yes and yes != group:
            result.extend((yes, group ^ yes))
        else:
            result.append(group)
    return result


def partition(live, ids):
    grid = matrix()
    parts = [live]
    for i, j in combinations(range(len(ids)), 2):
        parts = _split(parts, grid[ids[i]][ids[j]])
    return parts


def priority(parts, last):
    counts = [p.bit_count() for p in parts]
    collision = sum(n * n for n in counts)
    return (counts.count(1) if last else 0, len(counts), -collision, -max(counts))


def propose(live, remaining, width=3, *, information=False, prior_groups=None):
    """Search rows directly. Include both ends to distinguish stable ties.

    The first extension tries all rows at both ends of three anchor rows.
    The bounded beam omits most full batches. Its score is an estimate,
    never a proof of optimality.
    """
    require(
        0 < live <= FULL and live.bit_count() > 1 and remaining > 0, "no next question"
    )
    grid = matrix()
    last = remaining == 1 and not information
    paths = [
        ((idx,), prior_groups if prior_groups is not None else [live])
        for idx in (INDEX[(1, 1, 1)], INDEX[(None, 0, 2)], INDEX[(0, None, 1)])
    ]
    work = 0
    for stage in range(1, 5):
        candidates = {}
        for path, parts in paths:
            for new in range(len(ROWS)):
                if new in path:
                    continue
                for front in (False, True):
                    work += 1
                    groups = parts
                    for old in path:
                        cut = grid[new][old] if front else grid[old][new]
                        groups = _split(groups, cut)
                    key = tuple(sorted(groups))
                    if key not in candidates:
                        row = (new,) + path if front else path + (new,)
                        candidates[key] = (priority(groups, last), row, groups)
        # Keep distinct partitions first. Every tied ordering is resolved by
        # construction order, never by a hidden installation or ground truth.
        best = sorted(candidates.values(), key=lambda x: x[0], reverse=True)[:width]
        paths = [(row, groups) for _, row, groups in best]
        if len(paths[0][1]) == live.bit_count():
            # Extra rows cannot remove a distinction made earlier in a stable sort.
            break
    path, parts = paths[0]
    if len(parts) == 1:
        # Distinct behavior always has a distinguishing ordered input pair.
        for u, v in product(range(64), repeat=2):
            binary = grid[u][v] & live
            if binary and binary != live:
                path = (u, v)
                parts = [binary, live ^ binary]
                break
    if len(path) < 5:
        path = path + (path[0],) * (5 - len(path))
    require(len(parts) > 1, "could not discriminate")
    return [list(ROWS[i]) for i in path], work


def _spec(value):
    require(
        type(value) is list
        and 1 <= len(value) <= 3
        and all(
            type(item) is list
            and len(item) == 3
            and type(item[0]) is int
            and 0 <= item[0] < 3
            and type(item[1]) is type(item[2]) is bool
            for item in value
        )
        and len({item[0] for item in value}) == len(value),
        "invalid earlier key",
    )
    return tuple(map(tuple, value))


def _state(source, revision, budget, history, hint=None, challenged=False):
    require(
        type(source) is str
        and re.fullmatch(r"[a-z][a-z0-9_]{0,47}", source)
        and type(revision) is int
        and 1 <= revision <= 10**9,
        "invalid export scope",
    )
    require(
        type(budget) is int
        and 0 <= budget <= 8
        and type(history) is list
        and len(history) <= 32
        and type(challenged) is bool,
        "invalid history, challenge or total paid allowance",
    )
    previous = None if hint is None else _spec(hint)
    live = FULL
    used = set()
    cost = 0
    lost = 0
    for event in history:
        require(
            type(event) is dict
            and event.keys()
            == {"source", "revision", "rows", "order", "reference", "paid"}
            and type(event["revision"]) is int
            and event["revision"] == revision
            and type(event["source"]) is str
            and event["source"] == source
            and type(event["paid"]) is bool,
            "invalid or stale export",
        )
        ref = event["reference"]
        require(
            type(ref) is str
            and 0 < len(ref) <= 180
            and ref.isprintable()
            and ref == ref.strip()
            and ref not in used,
            "missing or repeated export reference",
        )
        used.add(ref)
        ids = row_ids(event["rows"])
        cost += int(event["paid"])
        if event["order"] is None:
            require(event["paid"], "only an unavailable paid reading may be null")
            lost += 1
        else:
            live = update(live, ids, event["order"])
    require(cost <= budget, "budget overrun")
    n = live.bit_count()
    remaining = budget - cost
    reply = dict(
        advisory_only=True,
        provisional=True,
        source=source,
        revision=revision,
        compatible=n,
        initial=len(SPECS),
        spent=cost,
        remaining=remaining,
        unavailable=lost,
        hint_compatible=None
        if previous is None
        else bool(live & (1 << SPECS.index(previous))),
        clause=None,
        spec=None,
        probe=None,
        charge=0,
        limit="Conditional on one stable lexicographic rule over the stated three fields. Verify scope and row identities externally. The clause is a suggestion only.",
    )
    # Budget counts charges, but each future result also needs a receipt slot.
    if remaining > 32 - len(history):
        reply["receipt_slots"] = 32 - len(history)
    return reply, live


def advise(source, revision, budget, history, hint=None, challenged=False):
    reply, live = _state(source, revision, budget, history, hint, challenged)
    n = reply["compatible"]
    remaining = reply.get("receipt_slots", reply["remaining"])
    if not n or challenged:
        return dict(
            reply,
            mode="review",
            reason="contract_challenged" if challenged else "inconsistent_receipts",
        )
    if n == 1:
        result = descriptions(live)[0]
        return dict(
            reply,
            mode="inactive",
            reason="unique_order",
            spec=result,
            clause=render(result),
        )
    if not remaining:
        return dict(
            reply,
            mode="unresolved",
            reason="history_full" if reply["remaining"] else "budget_exhausted",
        )
    rows, work = propose(live, remaining)
    outcomes = partition(live, row_ids(rows))
    return dict(
        reply,
        mode="experiment",
        reason="distinguishing_export",
        probe=rows,
        charge=1,
        possible_orders=len(outcomes),
        identifying_orders=sum(b.bit_count() == 1 for b in outcomes),
        worst_remaining=max(b.bit_count() for b in outcomes),
        extensions_tried=work,
    )
