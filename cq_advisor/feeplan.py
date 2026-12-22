"""Plan and replay informative checks. Display artificial fee advantages separately."""

from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json
from math import log2

from .contingent import SCENARIOS, engine, require, validate


def ratio(a, b):
    f = Fraction(a, b)
    return [f.numerator, f.denominator]


def pin(case, policy, history, probe):
    data = json.dumps(
        ["fees1", case, policy, history, probe],
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )
    return sha256(data.encode("ascii")).hexdigest()


def advise(case, history=(), policy="standalone"):
    validate(case)
    require(policy in ("standalone", "reserve", "base"), "unknown opening rule")
    limit = case["limit"]
    require(
        (type(history) is list or history == ()) and len(history) <= limit,
        "invalid history",
    )
    terminal, _, unrestricted = engine(case)
    signatures = tuple(
        sum((v == "1") << j for j, v in enumerate(test)) for test in case["checks"]
    )

    @lru_cache(None)
    def choices(mask, used, rates):
        # Each entry gives expected net, cost, number of tests in original mass units.
        step = used.bit_count()
        mass, base, _ = terminal(mask)
        table = {-1: (base, 0, 0)}
        if step == limit:
            return table
        for i, bits in enumerate(signatures):
            yes, no = mask & bits, mask & ~bits
            if (used >> i) & 1 or not yes or not no:
                continue
            cost = case["fees"][i] * rates[step] * mass
            child = []
            for subset in (yes, no):
                options = choices(subset, used | (1 << i), rates)
                child.append(max(options.values(), key=lambda x: x[0]))
            a, b, c = map(sum, zip(*child, strict=True))
            table[i] = a - cost, b + cost, c + mass
        return table

    def plan(mask, used, rates):
        mass, base, decision = terminal(mask)
        options = choices(mask, used, rates)
        best = max(x[0] for x in options.values())
        ties = [i for i, v in options.items() if v[0] == best]
        standalone = {-1: base}
        for i in options:
            if i >= 0:
                x = mask & signatures[i]
                standalone[i] = (
                    terminal(x)[1]
                    + terminal(mask ^ x)[1]
                    - mass * case["fees"][i] * rates[used.bit_count()]
                )
        selected = ties[0]
        audit = []
        for r in [(1, *s) for s in SCENARIOS] if not used else [rates]:
            current = choices(mask, used, r)
            attainable = max(v[0] for v in current.values())
            raw = unrestricted(mask, used, r)[0]
            require(raw >= attainable, "inconsistent information restriction")
            audit.append((r, attainable, raw, current))
        risk = {
            i: max(available - values[i][0] for _, available, _, values in audit)
            for i in ties
        }
        if not used:
            if policy == "standalone":
                selected = max(ties, key=standalone.get)
            if policy == "reserve":
                selected = min(ties, key=risk.get)
        gain, cost, count = options[selected]
        proposals = [
            dict(
                probe=None if i < 0 else i,
                net=ratio(net, mass),
                one_step=ratio(standalone[i], mass),
                optimal=i in ties,
            )
            for i, (net, _, _) in options.items()
        ]
        sensitivity = [
            dict(
                later=list(r[1:]),
                net=ratio(table[selected][0], mass),
                regret=ratio(attainable - table[selected][0], mass),
                advantage_from_uninformative_steps=ratio(raw - attainable, mass),
            )
            for r, attainable, raw, table in audit
        ]
        out = dict(
            advisory_only=True,
            policy=policy,
            probe=None,
            action=None,
            net=ratio(gain, mass),
            expected_fee=ratio(cost, mass),
            expected_checks=ratio(count, mass),
            direct_value=ratio(base, mass),
            worst_regret=ratio(risk[selected], mass),
            openings=proposals,
            optimal_count=len(ties),
            sensitivity=sensitivity,
            price_artifact=any(raw > attainable for _, attainable, raw, _ in audit),
        )
        if selected < 0:
            return dict(
                out,
                mode="inactive" if decision < 0 else "propose",
                action=None if decision < 0 else decision,
            )
        y = mask & signatures[selected]
        ym = terminal(y)[0]
        out.update(
            mode="experiment",
            probe=selected,
            probability_one=ratio(ym, mass),
            information_bits=-sum(v * log2(v) for v in (ym / mass, 1 - ym / mass)),
            charge=case["fees"][selected] * rates[used.bit_count()],
        )
        return out

    mask = (1 << len(case["weights"])) - 1
    used = spent = 0
    rates = (1, 1, 1)
    records = []
    try:
        for index in range(len(history) + 1):
            result = plan(mask, used, rates)
            i = result["probe"]
            token = None if i is None else pin(case, policy, records, i)
            if index == len(history):
                return dict(
                    result,
                    pin=token,
                    spent=spent,
                    remaining_checks=limit - index,
                    surviving=[j for j in range(len(case["weights"])) if mask >> j & 1],
                    sources=[x["source"] for x in records],
                    revealed_later=list(rates[1:]) if index else None,
                )
            event = history[index]
            keys = {"pin", "source", "probe", "value"}
            if not index:
                keys.add("later")
            require(
                i is not None
                and type(event) is dict
                and event.keys() == keys
                and event["pin"] == token
                and type(event["probe"]) is int
                and event["probe"] == i
                and type(event["value"]) is int
                and event["value"] in (0, 1)
                and type(event["source"]) is str
                and event["source"].isprintable()
                and event["source"] == event["source"].strip()
                and 1 <= len(event["source"]) <= 256,
                "need the proposed check, pin, reading and verified source reference",
            )
            if not index:
                later = event["later"]
                require(
                    type(later) is list
                    and len(later) == 2
                    and all(type(v) is int and 1 <= v <= 3 for v in later),
                    "first reading must include two later fee multipliers",
                )
                rates = (1, *later)
            spent += result["charge"]
            mask &= signatures[i] if event["value"] else ~signatures[i]
            require(mask != 0, "unreachable reading")
            used |= 1 << i
            records.append(event)
    finally:
        terminal.cache_clear()
        unrestricted.cache_clear()
        choices.cache_clear()
