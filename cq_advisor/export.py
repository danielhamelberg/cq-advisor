"""Offline ordering proposals. A field test challenges the model itself."""

from . import ordering as a, keyplan as k


def _values(spec, field):
    for col, desc, last in spec:
        if col == field:
            nums = [2, 1, 0] if desc else [0, 1, 2]
            return nums + [None] if last else [None] + nums
    return None


def challenge(spec, field):
    # A descending chain of predicted ranks forces strict comparisons. For
    # omission the unchanged cycle forces every value to tie. Duplicate ends
    # check ascending original position on full ties.
    rank = _values(spec, field)
    values = list(reversed(rank)) if rank else [0, 1, 2, None]
    return [
        [value if i == field else 1 for i in range(3)] for value in values + values[:1]
    ]


def missing(spec, history):
    """Reuse only controlled contrasts. This sufficient criterion can over-test."""
    strict = [set() for _ in range(3)]
    weak = [set() for _ in range(3)]
    stable = False
    for event in history:
        if event["order"] is None:
            continue
        rows = event["rows"]
        pos = [event["order"].index(i) for i in range(5)]
        for i, j in a.PAIRS:
            x, y = rows[i], rows[j]
            diff = [f for f in range(3) if x[f] != y[f]]
            if not diff:
                stable = True  # order was already checked against a surviving spec
            if len(diff) != 1:
                continue
            field = diff[0]
            if pos[i] > pos[j]:
                strict[field].add((y[field], x[field]))
            else:
                weak[field].add((x[field], y[field]))
    gaps = []
    for field in range(3):
        rank = _values(spec, field)
        if rank:
            if not set(zip(rank, rank[1:])).issubset(strict[field]):
                gaps.append(field)
        else:
            edges = weak[field]
            for middle in a._VALUES:
                edges.update(
                    {(x, y) for x, t in edges for u, y in edges if t == middle == u}
                )
            if len(edges) != 16:
                gaps.append(field)
    if not stable and not gaps:
        gaps.append(0)
    return gaps


def direct(spec):
    """Check signs, adjacent precedence, absence and input ties in 2–3 batches."""
    fields = [key[0] for key in spec]
    omitted = set(range(3)) - set(fields)
    rows = []
    if omitted:
        rows.append(
            [
                [value if j in omitted else 1 for j in range(3)]
                for value in (0, 1, 2, None, 0)
            ]
        )
    for i in reversed(range(len(fields))):
        batch = challenge(spec, fields[i])
        if i + 1 < len(fields):
            other = fields[i + 1]
            values = _values(spec, other)
            for row, rank in zip(batch, (0, 0, 1, 1, 0), strict=True):
                row[other] = values[rank]
        rows.append(batch)
    return rows


def _pending(spec, history):
    seen = [event["rows"] for event in history if event["order"] is not None]
    return [batch for batch in direct(spec) if batch not in seen]


def advise(
    source,
    revision,
    budget,
    history,
    hint=None,
    challenged=False,
    contract="preorder",
    strategy="discover",
):
    a.require(
        type(strategy) is str
        and strategy in ("discover", "verify")
        and (strategy != "verify" or contract == "preorder"),
        "invalid test strategy",
    )
    a.require(
        type(contract) is str and contract in ("preorder", "numeric"),
        "invalid sorting contract",
    )
    base, live = a._state(source, revision, budget, history, hint, challenged)
    strong = contract == "preorder"
    n = base["compatible"]
    left = base.get("receipt_slots", base["remaining"])
    base.update(
        contract=contract,
        strategy=strategy,
        limit=(
            "Requires a fixed lexicographic sort of three fields with a fixed total preorder per field and one global input tie direction."
            if strong
            else "Requires a stable lexicographic sort of three numeric fields with independent end null placement."
        )
        + " Verify the contract, revision, row identities and receipts externally. A clause is advisory only.",
    )
    if not live or challenged:
        return dict(
            base,
            mode="review",
            reason="contract_challenged" if challenged else "inconsistent_receipts",
        )
    spec = a.SPECS[next(a.indices(live))]
    if n > 1 and not left and base["remaining"]:
        return dict(base, mode="unresolved", reason="history_full")
    if strategy == "verify" and n > 1:
        target = a._spec(hint) if base["hint_compatible"] else spec
        todo = _pending(target, history)
        a.require(bool(todo), "ambiguous validation")
        if left < len(todo):
            return dict(
                base,
                mode="unresolved",
                reason="direct_checks_exceed_allowance",
                checks_left=len(todo),
            )
        return dict(
            base,
            mode="experiment",
            reason="challenge_candidate",
            probe=todo[0],
            charge=1,
            checks_left=len(todo),
        )
    if n == 1:
        gaps = missing(spec, history) if strong else []
        if gaps:
            todo = _pending(spec, history)
            if not todo:
                gaps = []
            elif len(todo) < len(gaps) and left >= len(todo):
                return dict(
                    base,
                    mode="experiment",
                    reason="challenge_candidate",
                    probe=todo[0],
                    charge=1,
                    checks_left=len(todo),
                )
        if not gaps:
            return dict(
                base,
                mode="inactive",
                reason="unique_order",
                spec=a.descriptions(live)[0],
                clause=a.render(spec),
            )
        if not left and base["remaining"]:
            return dict(base, mode="unresolved", reason="history_full", fields=gaps)
        if left < len(gaps):
            return dict(
                base,
                mode="unresolved",
                reason="field_checks_exceed_allowance",
                fields=gaps,
            )
        rows = challenge(spec, gaps[0])
        return dict(
            base,
            mode="experiment",
            reason="challenge_field_order",
            fields=gaps,
            probe=rows,
            charge=1,
        )
    if not left:
        return dict(base, mode="unresolved", reason="budget_exhausted")
    # Reserve enough for dedicated contrasts. A single mixed probe might
    # instead do both jobs. We do not claim a global impossibility bound.
    reserve = len(missing(spec, history)) if strong else 0
    if left <= reserve:
        return dict(
            base,
            mode="unresolved",
            reason="no_budget_for_separate_checks",
            reserve=reserve,
        )
    rows, work, checks = k.choose(live, left - reserve, balanced=True)
    stats = dict(designs_examined=work, continuation_checks=checks, reserve=reserve)
    if rows is None:
        return dict(base, mode="unresolved", reason="no_singleton_in_bank", **stats)
    groups = a.partition(live, a.row_ids(rows))
    return dict(
        base,
        mode="experiment",
        reason="distinguishing_export",
        probe=rows,
        charge=1,
        possible_orders=len(groups),
        identifying_orders=sum(b.bit_count() == 1 for b in groups),
        worst_remaining=max(b.bit_count() for b in groups),
        **stats,
    )
