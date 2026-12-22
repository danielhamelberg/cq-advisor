"""Hand-authored public simulation. No genuine reviews or host inference."""

from copy import deepcopy
import json
from time import perf_counter_ns

from .review import advise, digest


def token(name):
    return digest(["simulation", name])


def packet():
    """Example data, rejected by the ordinary operator-scoped entry point."""
    plan = {"schema": "reuse-plan-v1", "scope": "simulation", "producer": token("producer"),
            "assessor": token("assessor"), "candidate": token("strategy-v1"),
            "control": token("no-reuse"), "rubric": token("synthetic-payoff-v1"),
            "day": 100, "budget": 500, "trials": []}
    # Each tuple is a paired gross quality difference, in 1/10000 utility.
    differences = {"stable": [200, 190, 140, 180], "mixed": [250, 320, 220, 180, -80],
                   "surprise": [220, 230, 250, 180], "costly": [220, 270, 230, 240]}
    data = []
    for context, effects in differences.items():
        for i, effect in enumerate(effects):
            unit = token(f"{context}-{i}")
            plan["trials"].append({"unit": unit, "context": token(context), "batch": token(f"batch-{i // 2}"),
                                   "forecast": "tie" if context == "surprise" else "gain"})
            data.append({"unit": unit, "context": token(context), "candidate": plan["candidate"],
                         "control": plan["control"], "day": 101 + i,
                         "candidate_trace": token(unit + "-candidate"), "control_trace": token(unit + "-base"),
                         "quality": 6000 + effect, "base_quality": 6000,
                         "cost": 220 if context == "costly" else 190, "base_cost": 200, "status": "paired"})
    pin = digest(plan)
    reviews = {"schema": "reuse-review-v1", "assessor": plan["assessor"], "plan": pin,
               "day": 105, "records": []}
    for measurement in data:
        measurement["plan"] = pin
        delta = (measurement["quality"] - measurement["cost"]) - 5800
        reviews["records"].append({"unit": measurement["unit"], "evidence": digest(measurement),
                                   "outcome": "gain" if delta > 0 else "loss", "delta": delta})
    request = {k: plan[k] for k in ("candidate", "control", "rubric")}
    request.update(context=token("stable"), unit=token("next"), day=110, remaining=500, attempts=0)
    return dict(plan=plan, reviews=reviews, measurements=data, request=request, plan_pin=pin,
                review_pin=digest(reviews), simulation=True)


# The final number is a scripted, counterfactual *net* difference if applied.
# The selection function never sees these future outcomes.
SCENES = [
    ("repeatable-1", "stable", {}, 240),
    ("repeatable-2", "stable", {}, 220),
    ("undetected-shift", "stable", {}, -350),
    ("known-loss", "mixed", {}, -200),
    ("unreplicated-discovery", "surprise", {}, 150),
    ("new-context", "unseen", {}, 40),
    ("low-budget", "stable", {"remaining": 300}, 30),
    ("expired", "stable", {"day": 140}, -120),
    ("retry", "stable", {"attempts": 1}, -40),
    ("extra-cost", "costly", {}, 80),
]


def compare():
    example = packet()
    rows = []
    ns = 0
    for name, context, overrides, delta in SCENES:
        trial = deepcopy(example)
        trial["request"].update(context=token(context), unit=token(name), **overrides)
        start = perf_counter_ns()
        result = advise(**trial)
        ns += perf_counter_ns() - start
        off = advise(**trial, enabled=False)
        rows.append({"scene": name, "no_reuse": 0, "always": delta,
                     "selective": delta if result["mode"] == "consider" else 0,
                     "rollback": delta if off["mode"] == "consider" else 0,
                     "reasons": result["reasons"]})
    return {"scope": "hand-authored public simulation, no host evidence", "units": "net per 10000",
            "rows": rows, "selective_total_wall_ns": ns,
            "sums": {k: sum(row[k] for row in rows) for k in ("no_reuse", "always", "selective", "rollback")}}


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
