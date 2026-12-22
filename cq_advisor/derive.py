"""Distinguish a requested value from finite behavior of competing calculations."""

from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json

from .formula import calculate
from .plan import require


def encode(number):
    return [number.numerator, number.denominator]


def substitutions(expression, inputs):
    """Generate single-occurrence role errors that preserve the input answer."""
    calculate(expression, inputs)
    alternatives = [expression]
    for pos, k in enumerate(expression):
        if k not in inputs:
            continue
        for key in sorted(inputs):
            if k != key and inputs[k] == inputs[key]:
                alternatives.append(expression[:pos] + key + expression[pos + 1 :])
                require(
                    len(alternatives) <= 8,
                    "more than eight hypotheses, narrow the input",
                )
    return alternatives


def diagnose(expression, inputs, tests, budget, objective="behavior", history=()):
    hypotheses = substitutions(expression, inputs)
    report = _advise(
        hypotheses, inputs, tests, budget, objective, history, "substitute"
    )
    return dict(
        report,
        hypotheses=hypotheses,
        scope="one changed variable occurrence, supplied assignments only",
        case_warning="Check whether these roles can actually vary independently.",
    )


def advise(hypotheses, inputs, tests, budget, objective="answer", history=()):
    require(
        type(hypotheses) is list and 2 <= len(hypotheses) <= 8,
        "need two to eight expressions",
    )
    return _advise(hypotheses, inputs, tests, budget, objective, history, "explicit")


def _advise(hypotheses, inputs, tests, budget, objective, history, kind):
    require(
        type(hypotheses) is list and 1 <= len(hypotheses) <= 8,
        "invalid alternatives",
    )
    require(
        type(inputs) is dict and type(tests) is list and len(tests) <= 16,
        "need inputs and up to sixteen checks",
    )
    require(type(budget) is int and 0 <= budget <= 1000000, "invalid total budget")
    require(objective in ("answer", "behavior"), "choose answer or behavior")
    require(
        (type(history) is list or history == ()) and len(history) <= len(tests),
        "invalid measurement history",
    )
    for test in tests:
        require(
            type(test) is dict
            and test.keys() == {"inputs", "cost"}
            and type(test["inputs"]) is dict
            and test["inputs"].keys() == inputs.keys()
            and type(test["cost"]) is int
            and 1 <= test["cost"] <= 1000000,
            "every test needs the same input names and a positive integer price",
        )
    points = [inputs] + [t["inputs"] for t in tests]
    values = [
        tuple(calculate(expr, point)[0] for point in points) for expr in hypotheses
    ]
    targets = [v[:1] if objective == "answer" else v for v in values]
    contract = [kind, hypotheses, inputs, tests, budget, objective]

    def split(remaining, i):
        parts = {}
        for h in remaining:
            parts.setdefault(values[h][i + 1], []).append(h)
        return {key: tuple(ids) for key, ids in parts.items()}

    @lru_cache(None)
    def plan(remaining):
        if len({targets[h] for h in remaining}) == 1:
            return 0, None
        options = []
        for i, t in enumerate(tests):
            branches = split(remaining, i)
            if len(branches) == 1:
                continue
            costs = [plan(part)[0] for part in branches.values()]
            if None not in costs:
                options.append((t["cost"] + max(costs), i))
        return min(options, default=(None, None))

    remaining = tuple(range(len(values)))
    spent = 0
    sources = []
    for step in range(len(history) + 1):
        need, i = plan(remaining)
        out = dict(
            advisory_only=True,
            objective=objective,
            spent=spent,
            remaining=budget - spent,
            survivors=list(remaining),
            sources=list(sources),
            probe=None,
            pin=None,
            required=need,
            answer=None,
            provisional=True,
        )
        predictions = {values[h][0] for h in remaining}
        out["possible_answers"] = [encode(v) for v in sorted(predictions)]
        if need is None or need > budget - spent:
            require(step == len(history), "no affordable experiment was proposed")
            return dict(
                out,
                mode="unresolved",
                reason="indistinguishable" if need is None else "budget",
            )
        if i is None:
            require(step == len(history), "goal already resolved")
            return dict(
                out,
                mode="inactive",
                answer=encode(values[remaining[0]][0]),
                behavior=[encode(v) for v in values[remaining[0]]]
                if objective == "behavior"
                else None,
            )
        raw = json.dumps(
            ["derive1", contract, history[:step], i],
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        token = sha256(raw.encode()).hexdigest()
        branches = split(remaining, i)
        if step == len(history):
            out.update(
                mode="experiment",
                probe=i,
                pin=token,
                charge=tests[i]["cost"],
                reading_plan=[
                    dict(
                        reading=encode(v),
                        survivors=list(ids),
                        next_charge_bound=plan(ids)[0],
                    )
                    for v, ids in sorted(branches.items())
                ],
            )
            return out
        item = history[step]
        require(
            type(item) is dict
            and item.keys() == {"pin", "probe", "source", "value"}
            and item["pin"] == token
            and type(item["probe"]) is int
            and item["probe"] == i
            and type(item["source"]) is str
            and item["source"] == item["source"].strip()
            and 1 <= len(item["source"]) <= 256
            and item["source"].isprintable()
            and type(item["value"]) is list
            and len(item["value"]) == 2
            and all(type(n) is int and n.bit_length() <= 1024 for n in item["value"])
            and item["value"][1] > 0,
            "need pin, proposed test, source and exact [numerator, denominator]",
        )
        reading = Fraction(*item["value"])
        spent += tests[i]["cost"]
        sources.append(item["source"])
        if reading not in branches:
            require(
                step + 1 == len(history), "stop at the first inconsistent measurement"
            )
            out.update(
                mode="review",
                reason="outside_forecast",
                required=None,
                survivors=[],
                possible_answers=[],
                spent=spent,
                remaining=budget - spent,
                sources=sources,
            )
            return out
        remaining = branches[reading]
    raise ValueError("unreachable history")
