"""Identify the clarification that could change an optimal portfolio.

Do not use a coincidental common plan to bypass a requirement to establish intent.
"""

from .acceptance import compare
from .plan import require, number
from .portfolio import FRAMES, validate, enumerate_plans, totals


def compile_case(case, prior, prices, budget, contract):
    names = validate(case)
    require(
        type(prior) is dict and prior and set(prior) <= set(FRAMES),
        "need plausible frames and priors",
    )
    require(
        type(prices) is dict
        and set(prices) <= {"objective", "mandate", "both"}
        and all(number(c, 1e-10, 1000) for c in prices.values()),
        "invalid clarification menu",
    )
    require(
        contract in ("plan", "intent"),
        "state whether the task requires a plan or intent",
    )
    # Keep one representative for each identical membership pattern. At most 15.
    masks = {}
    samples = {}
    for frame in sorted(prior):
        field, mandatory = FRAMES[frame]
        plans = {
            p: totals(case, p)[field] for p in enumerate_plans(case, names, mandatory)
        }
        require(bool(plans), "no feasible plan under at least one plausible mandate")
        best = max(plans.values())
        for s, v in plans.items():
            if v == best:
                bits = "".join("1" if c in s else "0" for c in names)
                masks.setdefault(bits, set()).add(frame)
    for bits, covered in sorted(masks.items()):
        samples.setdefault(tuple(sorted(covered)), bits)
    if contract == "plan":
        choices = {p: {f: int(f in m) for f in prior} for m, p in samples.items()}
    else:
        choices = {f: {g: int(g == f) for g in prior} for f in prior}
    menu = {}
    for q, cost in prices.items():
        answers = {}
        for f in prior:
            metric, mandatory = FRAMES[f]
            answers[f] = dict(
                objective="impact" if metric == 1 else "reach",
                mandate="required" if mandatory else "optional",
                both=f,
            )[q]
        menu[q] = dict(cost=cost, predictions=answers)
    return dict(
        objective=case["brief"],
        metric="fully supported optimum less clarification charges",
        target=contract,
        budget=budget,
        prior=prior,
        decisions=choices,
        probes=menu,
    )


def recommend(case, *, prior, prices, budget, contract, observations=()):
    world = compile_case(case, prior, prices, budget, contract)
    result = compare(world, threshold=1, observations=observations)
    question = {
        "objective": "Should the plan maximize total impact or total reach?",
        "mandate": "Is continuity project A compulsory or optional?",
        "both": "Which outcome should be maximized, and is project A compulsory?",
    }
    result["question"] = question.get(result["probe"])
    result["response_options"] = (
        None
        if not result["probe"]
        else sorted(
            set(
                world["probes"][result["probe"]]["predictions"][f]
                for f in result["survivors"]
            )
        )
    )
    result["intent_identified"] = not result["issues"] and len(result["survivors"]) == 1
    result["contract"] = contract
    if contract == "plan" and result["decision"]:
        result["projects"] = [
            name
            for name, bit in zip(sorted(case["jobs"]), result["decision"], strict=True)
            if bit == "1"
        ]
    return result
