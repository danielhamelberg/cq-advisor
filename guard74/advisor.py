"""Replay a caller's immutable service log and reserve each possible continuation."""

from hashlib import sha256
import json
import re
from .engine import require, fee, costs, plan, choose, advance, State
from .coach import Account, pick, learn, OPTIONS, RULES

CHOICES = (
    "recent",
    "all",
    "three",
    "two",
    "simple",
    "protect",
    "unlocked",
    "individual",
)


def digest(value):
    raw = json.dumps(
        value, sort_keys=True, allow_nan=False, separators=(",", ":")
    ).encode()
    return sha256(b"allowance74/1\n" + raw).hexdigest()


def label(v):
    return type(v) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}", v)


def validate(q):
    require(
        type(q) is dict
        and set(q)
        == {
            "scope",
            "current",
            "reviewed",
            "full_report",
            "rule",
            "unit",
            "allowance",
            "groups",
            "history",
        }
    )
    require(all(type(q[k]) is bool for k in ("current", "reviewed", "full_report")))
    require(label(q["scope"]) and q["rule"] in CHOICES)
    require(type(q["unit"]) is int and 0 <= q["unit"] <= 64)
    require(type(q["allowance"]) is int and 0 <= q["allowance"] <= 16)
    groups = q["groups"]
    require(type(groups) is list and 1 <= len(groups) <= 64)
    require(type(q["history"]) is list and len(q["history"]) <= 5 * len(groups))
    ids = set()
    pins = set()
    for rows in groups:
        require(type(rows) is list and len(rows) == 3)
        for x in rows:
            require(type(x) is dict and set(x) == {"id", "digest", "estimate", "floor"})
            require(label(x["id"]) and x["id"].lower() not in ids)
            require(
                type(x["digest"]) is str
                and re.fullmatch("[0-9a-f]{64}", x["digest"])
                and x["digest"] not in pins
            )
            require(
                type(x["estimate"]) is type(x["floor"]) is int
                and 0 <= x["floor"] <= x["estimate"] < 100
                and x["estimate"] > 0
            )
            ids.add(x["id"].lower())
            pins.add(x["digest"])


def liability(node, u):
    if type(node) is int:
        return 0
    g, no, yes = node
    return fee(g, u) + max(liability(no, u), liability(yes, u))


def advise(q):
    validate(q)
    out = dict(mode="review", authority=False, advisory_only=True, next=None)
    if not q["current"] or not q["reviewed"]:
        return dict(out, reason="check_scope")
    log = q["history"]
    if q["full_report"]:
        require(not log)
        return dict(out, mode="skip", reason="prefer_full_report")
    rule = q["rule"]
    u = q["unit"]
    groups = q["groups"]
    base = 3 * (8 + u)
    limit = base * len(groups) + q["allowance"]
    # A started 0.30.0 job must replay its original selection rule, including
    # the final veto. Never change selection semantics halfway through a log.
    spec = {k: v for k, v in q.items() if k != "history"}
    legacy = digest(spec)
    if log:
        require(type(log[0]) is dict)
    old_rule = bool(log and log[0].get("contract") == legacy)
    contract = legacy if old_rule else digest({"allowance_v2": spec})
    selection_allowance = 16 if old_rule else q["allowance"]
    last = contract
    out.update(contract=contract, limit=limit, individual=base * len(groups))
    charged = count = 0
    state = Account() if rule in RULES else State()
    passed = []
    failed = []
    summary = []
    for number, rows in enumerate(groups, 1):
        ids = [r["id"] for r in rows]
        rates = tuple((r["estimate"], r["floor"]) for r in rows)
        ceiling = number * base + q["allowance"]
        cap = ceiling - charged
        initial = charged
        select = pick if rule in RULES else choose
        proposed = select(rule, rates, u, state, allowance=selection_allowance)
        planned = plan(rates, proposed)
        forecast = max(costs(planned, u))
        veto = forecast > cap
        selected = "individual" if veto else proposed
        node = plan(rates, selected)
        require(liability(node, u) <= cap)
        facts = []
        possible = list(range(8))
        while type(node) is tuple:
            g, no, yes = node
            cost = fee(g, u)
            query = dict(
                contract=contract,
                previous=last,
                group=number,
                ids=[ids[i] for i in range(3) if g & (1 << i)],
                fee=cost,
            )
            more = liability(node, u)
            require(charged + more <= ceiling)
            if count == len(log):
                yes_ids = [
                    ids[i] for i in range(3) if all(v & (1 << i) for v in possible)
                ]
                no_ids = [
                    ids[i] for i in range(3) if not any(v & (1 << i) for v in possible)
                ]
                reason = (
                    "limit"
                    if veto
                    else "observe_first"
                    if rule in RULES and number <= 2
                    else "individual_only"
                    if selected == "individual"
                    else "grouped"
                )
                recent = dict(zip(OPTIONS, state.totals)) if rule in RULES else None
                return dict(
                    out,
                    mode="ask",
                    reason=reason,
                    next=query,
                    receipt=last,
                    spent=charged,
                    remaining=limit - charged,
                    group=number,
                    prefix_limit=ceiling,
                    worst_remaining_in_group=more,
                    future_individual_reserve=(len(groups) - number) * base,
                    procedure=selected,
                    proposal=proposed,
                    proposal_worst=forecast,
                    history_costs=recent,
                    completed=summary,
                    established_pass=passed + yes_ids,
                    established_fail=failed + no_ids,
                    open_in_group=[x for x in ids if x not in yes_ids + no_ids],
                )
            item = log[count]
            require(type(item) is dict and set(item) == set(query) | {"result"})
            require(
                type(item["group"]) is int
                and type(item["fee"]) is int
                and all(item[k] == v for k, v in query.items())
            )
            require(item["result"] in ("pass", "fail", "unavailable"))
            last = digest(item)
            count += 1
            charged += cost
            if item["result"] == "unavailable":
                require(count == len(log))
                return dict(
                    out,
                    reason="missing_evidence",
                    spent=charged,
                    remaining=limit - charged,
                    receipt=last,
                    group=number,
                )
            bit = item["result"] == "pass"
            possible = [v for v in possible if ((v & g) == g) == bit]
            require(possible)
            facts.append((g, bit))
            node = yes if bit else no
        require(possible == [node])
        for i, k in enumerate(ids):
            (passed if node & (1 << i) else failed).append(k)
        if rule in RULES:
            state = learn(rule, rates, u, state, node, facts, allowance=q["allowance"])
        else:
            state = advance(rule, rates, u, state, node, facts)
        require(state.saved == number * base - charged and charged <= ceiling)
        summary.append(
            dict(
                group=number,
                procedure=selected,
                paid=charged - initial,
                saved_to_date=state.saved,
            )
        )
    require(count == len(log))
    return dict(
        out,
        mode="done",
        reason="statuses_forced",
        receipt=last,
        spent=charged,
        remaining=limit - charged,
        completed=summary,
        established_pass=passed,
        established_fail=failed,
        saved_to_date=base * len(groups) - charged,
    )
