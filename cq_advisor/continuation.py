"""Offline consistency checks for one precommitted maintenance observation."""

from hashlib import sha256
import json
from .maintenance import recommend
from .plan import require


def plan_pin(case, objective, probe):
    """Identity check only. Cannot attest when a plan or reading was created."""
    selected = case[probe]
    payload = dict(
        version=1,
        case=case,
        objective=objective,
        probe=probe,
        price=selected["price"],
        readings=selected["readings"],
    )
    return sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def maintenance(case, objective=None, *, observation=None, prior_pin=None):
    if observation is None:
        require(
            prior_pin is None, "a continuation requires both receipt and observation"
        )
        out = recommend(case, objective)
        if out["mode"] == "experiment":
            k = out["action"]
            out.update(
                plan_pin=plan_pin(case, objective, k),
                price=case[k]["price"],
                predicted_readings=case[k]["readings"],
            )
        return out
    require(
        type(prior_pin) is str
        and type(observation) is dict
        and objective in ("C", "L"),
        "replay the original criterion, plan pin and measured reading",
    )
    plan = recommend(case, objective)
    require(
        plan["mode"] == "experiment" and plan["action"] == observation.get("probe"),
        "mismatched purchase",
    )
    require(
        plan_pin(case, objective, plan["action"]) == prior_pin,
        "prior forecast or objective changed",
    )
    result = recommend(case, objective, observation)
    result["prior_pin"] = prior_pin
    return result
