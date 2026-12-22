"""Try an earlier ordering only when its ordinary alternatives remain affordable."""

from . import ordering as a, export as e, keyplan as k


def _response(group, ids):
    # Construct one hypothetical output permutation from its inversion bits.
    grid = a.matrix()
    bit = group & -group
    places = list(range(5))
    for i, j in a.PAIRS:
        if grid[ids[i]][ids[j]] & bit:
            places[i] += 1
            places[j] -= 1
    return sorted(range(5), key=places.__getitem__)


def affordable(live, history, left):
    """Sufficient condition for discover() to finish on every ordinary reply."""
    if left >= 5:
        return True
    spec = a.SPECS[next(a.indices(live))]
    spare = left - len(e.missing(spec, history))
    if live.bit_count() == 1:
        return spare >= 0 or len(e._pending(spec, history)) <= left
    if spare >= 2:
        return True
    if spare < 1:
        return False
    return any(k.separates(live, parts) for parts, _ in k.bank("broad"))


def branches(live, history, left, probe):
    ids = a.row_ids(probe)
    for count, group in enumerate(a.partition(live, ids), 1):
        assumption = dict(rows=probe, order=_response(group, ids))
        if not affordable(group, [*history, assumption], left - 1):
            return False, count
    return True, count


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
    request = dict(
        source=source,
        revision=revision,
        budget=budget,
        history=history,
        hint=hint,
        challenged=challenged,
    )
    a.require(
        type(strategy) is str and type(contract) is str, "invalid strategy or contract"
    )
    if strategy != "protected":
        return e.advise(**request, contract=contract, strategy=strategy)
    a.require(contract == "preorder", "protected requires preorder")
    base, live = a._state(**request)
    left = base.get("receipt_slots", base["remaining"])
    checks = 0
    use = False
    if not challenged and live.bit_count() > 1 and left:
        direct = e.advise(**request, strategy="verify")
        if direct["probe"]:
            use, checks = branches(live, history, left, direct["probe"])
            if not use and not affordable(live, history, left):
                # With no proven fallback at this budget, try direct verification.
                return dict(
                    direct, strategy=strategy, branch_checks=checks, route="limited"
                )
    if use:
        return dict(direct, strategy=strategy, branch_checks=checks, route="direct")
    fallback = e.advise(**request)
    return dict(fallback, strategy=strategy, branch_checks=checks, route="discovery")
