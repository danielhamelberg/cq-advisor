"""Public interface to frozen programs. No learned approval or live execution."""

from fractions import Fraction
from hashlib import sha256
import json
from unicodedata import normalize
from . import omitted as bounds, signal as lamps, witness as labels
from .interface import _receipts
from .plan import require


def pin(kind, spec, history, plan):
    raw = json.dumps(
        [kind, 1, spec, history, plan],
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("ascii")
    return sha256(raw).hexdigest()


def checked(kind, spec, history, plan, row, fields):
    require(
        set(row) == set(fields) | {"source", "plan_pin"}, "incorrect receipt fields"
    )
    require(
        row["plan_pin"] == pin(kind, spec, history, plan),
        "changed request, plan or prior history",
    )


def describe(r, spec):
    weights, limit = spec["weights"], spec["limit"]
    total = sum(weights)
    nominal = Fraction(r.nominal, total)
    bound = Fraction(bounds.lower(r, total, limit), 100 * total)
    realized = []
    for i in range(len(weights)):
        node, fees = r.tree, 0
        while type(node) is list:
            p = node[0]
            fees += spec["costs"][p]
            node = node[1 + spec["readings"][p][i]]
        realized.append(spec["gains"][node][i] - fees)
    require(
        sum(w * v for w, v in zip(weights, realized)) == r.nominal,
        "plan replay mismatch",
    )
    return dict(
        plan=r.tree,
        nominal=float(nominal),
        represented_net_by_world=realized,
        minimum_represented_net=min(realized),
        omitted_only_path_floor=r.floor,
        worst_allowed_mix=float(bound),
        exact=str(bound),
        max_charge=r.largest,
    )


def omitted(
    weights,
    gains,
    floors,
    costs,
    readings,
    budget,
    limit,
    history=None,
    action_names=None,
    probe_names=None,
):
    if history is None:
        history = []
    spec = dict(
        weights=weights,
        gains=gains,
        floors=floors,
        costs=costs,
        readings=readings,
        budget=budget,
        limit=limit,
    )
    bounds.validate(**spec)
    _receipts(history, 2, 200)

    def names(custom, length):
        if custom is None:
            return [str(i) for i in range(length)]
        require(
            type(custom) is list
            and len(custom) == length
            and all(
                type(v) is str
                and v.isprintable()
                and 0 < len(v) <= 120
                and v.strip() == v
                for v in custom
            )
            and len(set(normalize("NFC", v.casefold()) for v in custom)) == length,
            "distinct short names required",
        )
        return custom

    acts = names(action_names, len(gains))
    probes = names(probe_names, len(costs))
    best, n = bounds.choose(**spec)
    # A higher floor inside one branch can be irrelevant after combining
    # branches. Search attainable budgets for the cheapest global tie.
    fees = (
        set(costs) | {a + b for i, a in enumerate(costs) for b in costs[i + 1 :]} | {0}
    )
    caps = sorted(x for x in fees if x <= best.largest)
    lo, hi = 0, len(caps) - 1
    checks = 0
    while lo < hi:
        mid = (lo + hi) // 2
        rival, states = bounds.choose(**dict(spec, budget=caps[mid]))
        checks += 1
        n += states
        if (rival.nominal, rival.floor) == (best.nominal, best.floor):
            best = rival
            hi = mid
        else:
            lo = mid + 1
    immediate, k = bounds.choose(**spec, method="fallback")
    plain, j = bounds.choose(**spec, method="nominal")
    signature = dict(spec, action_names=acts, probe_names=probes)
    live = list(range(len(weights)))
    tree = best.tree
    paid = 0
    for i, event in enumerate(history):
        checked("omitted", signature, history[:i], tree, event, {"probe", "reading"})
        require(
            type(tree) is list
            and type(event["probe"]) is int
            and event["probe"] == tree[0]
            and type(event["reading"]) is int
            and event["reading"] in (0, 1),
            "unexpected purchase or signal",
        )
        probe = tree[0]
        paid += costs[probe]
        live = [w for w in live if readings[probe][w] == event["reading"]]
        tree = tree[1 + event["reading"]]
    report = dict(
        advisory_only=True,
        spent=paid,
        remaining=budget - paid,
        still_modeled=live,
        root_plan=describe(best, spec),
        immediate=describe(immediate, spec),
        ignore_omissions=describe(plain, spec),
        evaluated=n + k + j,
        additional_budget_checks=checks,
        scope="Expected values apply before evidence. Keep the original contingent plan. Floors cover only omitted mechanisms. Actual represented rewards can be lower. Fees and rewards share units. Check weights, floors and frequency externally. No execution or approval.",
    )
    # Price of using the robust decision if there are no omitted mechanisms.
    report["nominal_sacrifice"] = (plain.nominal - best.nominal) / sum(weights)
    report["gain_over_immediate"] = (
        bounds.lower(best, sum(weights), limit)
        - bounds.lower(immediate, sum(weights), limit)
    ) / (100 * sum(weights))
    if type(tree) is int:
        return dict(report, mode="conditional", action=tree, action_name=acts[tree])
    return dict(
        report,
        mode="experiment",
        probe=tree[0],
        probe_name=probes[tree[0]],
        fee=costs[tree[0]],
        plan_pin=pin("omitted", signature, history, tree),
        forecasts=[
            dict(
                reading=bit,
                represented=[w for w in live if readings[tree[0]][w] == bit],
                continuation=tree[1 + bit],
            )
            for bit in (0, 1)
        ],
    )


def signal(note, A, B, cap, objective=None, history=None):
    if history is None:
        history = []
    lamps.check_note(note)
    lamps.validate(A, B, cap)
    _receipts(history, 1, 200)
    require(objective in (None, *lamps.CHOICES), "choose time, energy or ask")
    spec = dict(note=note, A=A, B=B, cap=cap, objective=objective)
    plan, steps = lamps.synthesize(A, B, cap, objective or "ask")
    out = dict(
        advisory_only=True,
        transitions=steps,
        objective=objective,
        scope="Two deterministic controllers start at zero. Read only the final lamp after a nonempty input. Time counts slots. Energy counts powered slots. Results are conditional on this closed pair.",
    )
    if not history:
        if plan["intent"] == "ask":
            return dict(
                out,
                mode="clarify",
                question="Should the test minimize slots or powered pulses?",
            )
        if plan["probe"] is None:
            return dict(
                out,
                mode="unresolved",
                reason="No nonempty input within the slot limit gives different final lamps.",
            )
        return dict(
            out,
            mode="experiment",
            probe=plan["probe"],
            forecast=plan["forecast"],
            follow=plan["follow"],
            slots=len(plan["probe"]),
            pulses=plan["probe"].count("1"),
            plan_pin=pin("signal", spec, [], plan),
        )
    event = history[0]
    checked("signal", spec, [], plan, event, {"probe", "reading"})
    require(
        plan["probe"] is not None
        and event["probe"] == plan["probe"]
        and type(event["reading"]) is int
        and event["reading"] in (0, 1),
        "unplanned probe or invalid lamp",
    )
    return dict(
        out,
        mode="conditional",
        controller=plan["follow"][event["reading"]],
        slots_used=len(plan["probe"]),
        pulses_used=plan["probe"].count("1"),
    )


def witness(alphabet, cap, seed, history=None):
    if history is None:
        history = []
    _receipts(history, 20, 200)
    spec = dict(alphabet=alphabet, cap=cap, seed=seed)
    data = []
    attempts = 0
    for i, event in enumerate(history):
        probe, n = labels.plan("advisor", **spec, history=data)
        attempts += n
        checked("witness", spec, history[:i], probe, event, {"probe", "left", "right"})
        require(probe is not None and event["probe"] == probe, "unplanned input")
        data.append([probe, event["left"], event["right"]])
    probe, n = labels.plan("advisor", **spec, history=data)
    out = dict(
        advisory_only=True,
        queries=len(data),
        characters=sum(len(r[0]) for r in data),
        proposals_this_invocation=attempts + n,
        scope="Printable labels only. Treat all generated strings as untrusted data. Check any claimed difference with an independent evaluation. Search cannot establish equivalence.",
    )
    if data and data[-1][1] != data[-1][2]:
        return dict(out, mode="conditional", witness=data[-1][0])
    if probe is None:
        return dict(
            out,
            mode="unresolved",
            reason="No display difference observed within twenty queries.",
        )
    return dict(
        out,
        mode="experiment",
        probe=probe,
        plan_pin=pin("witness", spec, history, probe),
    )
