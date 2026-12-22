"""Small, closed search over competing numerical rules and possible measurements."""

from itertools import product
from .plan import HISTORY_LIMIT, require, label, number
from .session import replay


def generate(fields):
    # Explicit, auditable hypothesis grammar. No expression evaluation.
    for i, field in enumerate(fields):
        yield field, lambda x, i=i: x[i]
        for j in range(i):
            left = fields[j]
            for name, op in (
                ("min", min),
                ("max", max),
                ("sum", lambda a, b: a + b),
                ("gap", lambda a, b: abs(a - b)),
                ("product", lambda a, b: a * b),
            ):
                yield (
                    f"{name}({left},{field})",
                    lambda x, i=i, j=j, op=op: op(x[j], x[i]),
                )


def synthesize(brief, fields, domains, examples, price, budget, *, excluded=()):
    """Infer compatible candidates from supplied examples and propose an experiment."""
    require(
        type(brief) is dict
        and set(brief) == {"objective", "metric", "target"}
        and all(map(label, brief.values())),
        "need objective, metric and measurable target",
    )
    require(
        type(fields) is list
        and 2 <= len(fields) <= 4
        and all(label(f) and f.isidentifier() and len(f) < 40 for f in fields)
        and len(fields) == len(set(fields)),
        "expected 2-4 distinct field names",
    )
    require(
        type(domains) is list
        and len(domains) == len(fields)
        and all(
            type(d) is list
            and 1 <= len(d) <= 8
            and all(type(i) is int and abs(i) <= 10000 for i in d)
            and len(d) == len(set(d))
            for d in domains
        ),
        "give a finite domain of small integers per field",
    )
    require(number(price, 1e-10) and number(budget, hi=1000), "invalid price or budget")
    require(type(examples) is list and len(examples) <= HISTORY_LIMIT, "invalid examples")
    legal = set(product(*domains))
    require(len(legal) <= 64, "limit to 64 combinations")
    require(
        type(excluded) in (tuple, list)
        and all(
            type(x) is list and all(type(n) is int for n in x) and tuple(x) in legal
            for x in excluded
        ),
        "invalid exclusion",
    )
    legal -= {tuple(x) for x in excluded}
    seen = set()
    for ex in examples:
        require(
            type(ex) is dict
            and set(ex) == {"input", "value", "source"}
            and type(ex["input"]) is list
            and all(type(n) is int for n in ex["input"])
            and tuple(ex["input"]) in legal
            and type(ex["value"]) is int
            and label(ex["source"])
            and ex["source"].strip() not in seen,
            "incomplete or duplicated evidence",
        )
        seen.add(ex["source"].strip())
    candidates = {
        name: f
        for name, f in generate(fields)
        if all(f(e["input"]) == e["value"] for e in examples)
    }
    if not candidates:
        return dict(
            advisory_only=True,
            mode="review",
            reason="no generated rule fits all readings",
        )
    remaining = sorted(legal - {tuple(e["input"]) for e in examples})
    # The pre-existing examples are paid outside the new budget, but a new
    # result still has to fit in the next complete request.
    slots = HISTORY_LIMIT - len(examples)
    case = dict(
        brief,
        prior=dict.fromkeys(candidates, 1 / len(candidates)),
        budget=budget,
        decisions={k: {w: int(w == k) for w in candidates} for k in candidates},
        probes={
            str(x): dict(
                cost=price, predictions={w: str(f(x)) for w, f in candidates.items()}
            )
            for x in remaining if slots
        },
    )
    settings = {"objective_mode": "agreement"}
    if slots == 1:
        settings["depth"] = 1
    result = replay(case, [], settings=settings)
    result.update(receipt_slots=slots, effective_horizon=min(2, slots))
    if not slots and result["mode"] == "unresolved":
        result["reason"] = "history_full"
    result.update(
        assumptions=[
            "uniform prior over surviving expressions",
            "deterministic readings",
            "expression identity is the target",
            "one fixed price per future test",
            "finite grammar may omit the true rule",
        ],
        retained_sources=sorted(seen),
        candidate_case=case,
    )
    return result
