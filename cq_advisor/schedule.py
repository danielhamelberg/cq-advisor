"""Check the fee and both benefits of a proposed public schedule before reporting it."""

from .compromise import propose, frontier, totals


def schedule(case, contract, tolerance=None, objective=None):
    result = propose(case, contract, tolerance, objective)
    # The canonical plans are intermediate witnesses, not final offers.
    result["reference_plans"] = result.pop("individual")
    result["refinement_states"] = result["refinement_transitions"] = 0
    result["improved_tie"] = False
    if result["plan"] is None or result["reason"] == "joint_search":
        return result
    # Retain the incumbent first benefit and fee ceiling. The incumbent is
    # feasible, so maximizing second benefit here cannot reduce either one.
    best, n, t = frontier(dict(case, budget=result["fee"]), result["benefits"][0])
    benefit = totals(case, best)
    fee = sum(case["jobs"][j][2] for j in best)
    result.update(refinement_states=n, refinement_transitions=t)
    if fee > result["fee"] or any(x < y for x, y in zip(benefit, result["benefits"])):
        raise ValueError("inconsistent schedule refinement")
    if benefit != result["benefits"] or fee < result["fee"]:
        result.update(
            improved_tie=True,
            plan=best,
            fee=fee,
            benefits=benefit,
            losses=[a - b for a, b in zip(result["maxima"], benefit)],
        )
    return result
