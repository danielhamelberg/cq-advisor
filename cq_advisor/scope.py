"""Distinguish a supported one-off answer from a reusable interpretation."""

from itertools import combinations
from .plan import require


def _name(x):
    return type(x) is str and 0 < len(x) <= 120 and bool(x.strip()) and x.isprintable()


def check(menus, current, contract):
    """Use only the supplied acceptable sets. Do not infer a preference from a tie."""
    require(
        type(menus) is dict
        and 1 <= len(menus) <= 64
        and all(_name(k) for k in menus)
        and _name(current)
        and current in menus,
        "supply bounded named menus including the current item",
    )
    require(
        contract in ("decision", "intent"),
        "state whether the task requires a decision or intent",
    )
    first = menus[current]
    require(
        type(first) is dict and 1 <= len(first) <= 8 and all(map(_name, first)),
        "supply one to eight plausible objectives",
    )
    objectives = sorted(first)

    def evaluate(menu):
        require(
            type(menu) is dict and set(menu) == set(objectives),
            "all objectives are required for every menu",
        )
        require(
            all(
                type(row) is list
                and 1 <= len(row) <= 64
                and all(map(_name, row))
                and len(set(row)) == len(row)
                for row in menu.values()
            ),
            "supply a nonempty list of distinct acceptable choices per objective",
        )
        pools = {k: set(v) for k, v in menu.items()}

        def overlap(group):
            return set.intersection(*(pools[k] for k in group))

        common = sorted(overlap(objectives))
        conflict = None
        if not common:
            conflict = next(
                list(group)
                for size in range(2, len(objectives) + 1)
                for group in combinations(objectives, size)
                if not overlap(group)
            )
        pairs = [list(g) for g in combinations(objectives, 2) if not overlap(g)]
        return dict(
            common=common,
            minimal_conflict=conflict,
            disjoint_pairs=pairs,
            identifies_if_consistent=len(pairs)
            == len(objectives) * (len(objectives) - 1) // 2,
        )

    assessment = {k: evaluate(menu) for k, menu in menus.items()}
    agreed = assessment[current]["common"]
    known = len(objectives) == 1
    allowed = agreed if known or contract == "decision" else []
    return dict(
        advisory_only=True,
        contract=contract,
        current=current,
        mode="conditional" if allowed else "clarify",
        proposals=allowed,
        possible_objectives=objectives,
        intent_if_given=objectives[0] if known else None,
        scope="This item only. No preference evidence or authorization is created by coincident choices.",
        review_items=[
            k
            for k in menus
            if k != current
            and (not assessment[k]["common"] or (contract == "intent" and not known))
        ],
        assessments=assessment,
    )
