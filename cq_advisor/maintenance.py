"""One reversible measurement before a bounded maintenance recommendation."""

import re
from .plan import require

METRICS = {"C": "cpu", "L": "lag"}
ACTIONS = "KPXY"


def integer(v, lo, hi):
    return type(v) is int and lo <= v <= hi


def validate(case):
    require(
        type(case) is dict
        and case.keys() == {"note", "cpu", "lag", "budget", "X", "Y"},
        "missing or unexpected contract fields",
    )
    note = case["note"]
    require(
        type(note) is str
        and note.isascii()
        and note.isprintable()
        and 0 < len(note.strip())
        and len(note) <= 170
        and "<|" not in note,
        "short printable contract required",
    )
    require(integer(case["budget"], 0, 9), "invalid budget")
    for key in METRICS.values():
        values = case[key]
        require(
            type(values) is list
            and len(values) == 3
            and all(integer(v, -20, 20) for v in values),
            "require three signed integer savings in [-20,20]",
        )
    for k in ("X", "Y"):
        probe = case[k]
        require(
            type(probe) is dict
            and probe.keys() == {"price", "readings"}
            and integer(probe["price"], 1, 9)
            and type(probe["readings"]) is str
            and re.fullmatch("[01]{3}", probe["readings"]),
            "invalid price or missing binary forecast",
        )


def calculate(case, observation=None):
    """Sum utility over equiprobable live scenarios. Sunk fees remain separate."""
    validate(case)
    if observation is not None:
        require(
            type(observation) is dict
            and observation.keys() == {"probe", "reading"}
            and observation["probe"] in ("X", "Y")
            and observation["reading"] in ("0", "1"),
            "one observed binary diagnostic required",
        )
        p = case[observation["probe"]]
        require(p["price"] <= case["budget"], "over budget")
        live = [i for i, x in enumerate(p["readings"]) if x == observation["reading"]]
        require(live, "observation contradicts every forecast")
        return {
            k: dict(K=0, P=sum(case[field][i] for i in live))
            for k, field in METRICS.items()
        }

    result = {}
    for metric, field in METRICS.items():
        values = case[field]
        row = dict(K=0, P=sum(values))
        for probe in ("X", "Y"):
            price = case[probe]["price"]
            if price > case["budget"]:
                row[probe] = None
                continue
            if_one = sum(v for v, b in zip(values, case[probe]["readings"]) if b == "1")
            row[probe] = max(0, if_one) + max(0, row["P"] - if_one) - 3 * price
        result[metric] = row
    return result


def preferred(case, row):
    feasible = [k for k in row if row[k] is not None]
    return min(
        feasible,
        key=lambda k: (
            -row[k],
            case[k]["price"] if k in ("X", "Y") else 0,
            ACTIONS.index(k),
        ),
    )


def policy(case, table):
    """Materialize contingent choices for both rival objectives before a reading."""
    out = {}
    for metric, row in table.items():
        action = preferred(case, row)
        instructions = {}
        if action in ("X", "Y"):
            for bit in sorted(set(case[action]["readings"])):
                total = sum(
                    x
                    for x, b in zip(case[METRICS[metric]], case[action]["readings"])
                    if b == bit
                )
                instructions[bit] = "P" if total > 0 else "K"
        out[metric] = dict(action=action, follow=instructions)
    return out


def rule(note):
    """Cheap conservative lexical control. No position, outcome or answer key."""
    s = note.lower()
    if re.search(
        r"\b(?:undecided|unsettled|unclear|unresolved|disagree\w*|conflict\w*|pending|tbd|both|either|equal\w*|unless|subject to|budget|threshold|ceiling|cap|without|neither)\b|\d",
        s,
    ):
        return "Q"
    found = set()
    binding = set()
    for part in re.split(
        r"[,.:;!?]|\b(?:but|while|whereas|instead of|rather than)\b", s
    ):
        if re.search(
            r"\b(?:retir\w*|formerly|previous\w*|old|ignor\w*|withdraw\w*|discard\w*|supersed\w*|abandon\w*|no longer|not|never|drop\w*|historical|background|reject\w*|cancel\w*)\b",
            part,
        ):
            continue
        labels = set()
        if re.search(r"\b(?:cpu|compute|computing|processor|cores?|cycles?)\b", part):
            labels.add("C")
        if re.search(
            r"\b(?:latency|delays?|lag|tail|response time|wait\w*|slow\w*)\b", part
        ):
            labels.add("L")
        found.update(labels)
        if re.search(
            r"\b(?:alone|depends on|binding|controls|decides|governs|sole|only live)\b",
            part,
        ):
            binding.update(labels)
    if binding:
        found = binding
    return next(iter(found)) if len(found) == 1 else "Q"


def recommend(case, objective=None, observation=None):
    """The host remains responsible for confirming the actual contract."""
    require(
        objective in (None, "Q", "C", "L"), "choose a supported objective or clarify"
    )
    if observation is not None:
        require(
            type(observation) is dict
            and observation.keys() == {"probe", "reading", "source"}
            and type(observation["source"]) is str
            and observation["source"].isprintable()
            and 0 < len(observation["source"].strip()) <= 256,
            "observation requires a source",
        )
    observed = (
        None
        if observation is None
        else {k: observation[k] for k in ("probe", "reading")}
    )
    values = calculate(case, observed)
    hypotheses = policy(case, values)
    suggested = rule(case["note"])
    spent = 0 if observed is None else case[observed["probe"]]["price"]
    n = (
        3
        if observed is None
        else case[observed["probe"]]["readings"].count(observed["reading"])
    )
    action = hypotheses[objective]["action"] if objective in METRICS else None
    return dict(
        advisory_only=True,
        mode="clarify"
        if action is None
        else "experiment"
        if action in ("X", "Y")
        else "inactive"
        if action == "K"
        else "conditional",
        interpretation_hint=suggested,
        objective=objective,
        action=action,
        observation=observation,
        competing_plans=hypotheses,
        net_totals=values,
        denominator=n,
        spent=spent,
        remaining=case["budget"] - spent,
        scope="Forecasts assume three equally likely workloads and a known active criterion. Past fees are excluded from remaining net. Recheck all restrictions. No execution or approval.",
    )
