"""Choose one affordable next observation while protecting an explicit objective."""

from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
import json
import re
from .engine import require, validate, best, scores, compare
from .tree import PROMISES, acceptable, pivotal


def ident(s):
    return type(s) is str and re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", s)


def money(n):
    return type(n) is int and 1 <= n <= 1000000


def vector(v, n):
    return (
        type(v) is list
        and len(v) == n
        and all(type(x) is int and abs(x) <= 10**9 for x in v)
    )


def unpack(d):
    require(
        type(d) is dict
        and set(d)
        == {
            "scope",
            "current",
            "reviewed",
            "plans",
            "sources",
            "promise",
            "budget",
            "history",
        }
    )
    require(
        ident(d["scope"]) and all(type(d[k]) is bool for k in ("current", "reviewed"))
    )
    require(
        d["promise"] in PROMISES
        and type(d["budget"]) is int
        and 0 <= d["budget"] <= 64000000
    )
    names = d["plans"]
    require(
        type(names) is list
        and 1 <= len(names) <= 64
        and all(ident(k) for k in names)
        and len(set(names)) == len(names)
    )
    require(type(d["history"]) is list and len(d["history"]) <= 64)
    require(type(d["sources"]) is list and 1 <= len(d["sources"]) <= 64)
    ids = []
    table = []
    fees = []
    for row in d["sources"]:
        require(type(row) is dict and set(row) == {"id", "fee", "outcomes"})
        require(ident(row["id"]) and row["id"] not in ids and money(row["fee"]))
        options = row["outcomes"]
        require(type(options) is list and 1 <= len(options) <= 8)
        unique = []
        for v in options:
            require(vector(v, len(names)))
            if v not in unique:
                unique.append(v)
        require(len(unique) <= 2)
        table.append(unique)
        ids.append(row["id"])
        fees.append(row["fee"])
    validate(table)
    contract = sha256(
        b"cq-decision-1\0"
        + json.dumps(
            dict(
                scope=d["scope"],
                budget=d["budget"],
                ids=ids,
                plans=names,
                prices=fees,
                table=table,
                promise=d["promise"],
            ),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    paid = 0
    stale = False
    seen = set()
    blocked = set()
    for record in d["history"]:
        require(type(record) is dict and record.get("state") in ("verified", "expired"))
        verified = record["state"] == "verified"
        require(
            set(record)
            == {"id", "contract", "fee", "state"} | ({"values"} if verified else set())
        )
        require(
            type(record["contract"]) is str
            and re.fullmatch(r"[a-f0-9]{64}", record["contract"])
            and money(record["fee"])
            and ident(record["id"])
        )
        require(not verified or vector(record["values"], len(names)))
        paid += record["fee"]
        if (
            record["contract"] != contract
            or record["id"] in seen
            or record["id"] not in ids
        ):
            stale = True
            continue
        i = ids.index(record["id"])
        seen.add(record["id"])
        if fees[i] != record["fee"] or verified and record["values"] not in table[i]:
            stale = True
        elif verified:
            table[i] = [record["values"]]
        else:
            blocked.add(i)
    header = dict(
        contract=contract,
        spent=paid,
        remaining=max(0, d["budget"] - paid),
        authority=False,
        advisory_only=True,
        mode="review",
        next=None,
        decision=None,
    )
    if stale or paid > d["budget"] or not d["current"] or not d["reviewed"]:
        return dict(header, reason="review_scope_or_observations"), None
    return header, (ids, names, table, fees, blocked)


def affordable(allowed, prices, budget, blocked):
    """Minimum uniform expected cost among policies meeting a hard path cap."""
    n = len(prices)
    require(n <= 8 and len(allowed) == 1 << n and all(allowed))

    @lru_cache(None)
    def visit(known, ones):
        states = [j for j in range(1 << n) if (j & known) == ones]
        used = sum(prices[i] for i in range(n) if (known >> i) & 1)
        common = allowed[states[0]]
        for j in states[1:]:
            common &= allowed[j]
        if common:
            answer = (common & -common).bit_length() - 1
            return 0, (0, 0, -1, answer) if used <= budget else None
        candidates = []
        floors = []
        for i in range(n):
            if known >> i & 1 or i in blocked:
                continue
            more = known | 1 << i
            a, left = visit(more, ones)
            b, right = visit(more, ones | 1 << i)
            if a is not None and b is not None:
                floors.append(prices[i] + max(a, b))
            if left and right:
                candidates.append(
                    (
                        len(states) * prices[i] + left[0] + right[0],
                        prices[i] + max(left[1], right[1]),
                        i,
                        -1,
                    )
                )
        return min(floors, default=None), min(candidates, default=None)

    return visit(0, 0)


def advise(request):
    report, data = unpack(request)
    if data is None:
        return report
    ids, names, table, fees, expired = data
    mode = request["promise"]
    active = [i for i, row in enumerate(table) if len(row) > 1]
    require(len(active) <= 8)
    values = []
    # These are per-source utility vectors of each plan, not an aggregate tally.
    identities = []
    for m in range(1 << len(active)):
        idx = [0] * len(table)
        for j, i in enumerate(active):
            idx[i] = m >> j & 1
        values.append(scores(table, idx))
        identities.append(
            list(zip(*(r[k] for r, k in zip(table, idx, strict=True)), strict=True))
        )
    winners = list(map(best, values))
    allowed = acceptable(values, identities, mode)
    pivotal_rows = pivotal(winners, len(active))
    base = winners[0]
    proof = compare(table, base)
    require(proof["stable"] == (len(set(winners)) == 1))
    report.update(
        promise=mode,
        scenarios=len(values),
        named_winners=[names[i] for i in sorted(set(winners))],
        pivotal_for_named_plan=[ids[active[j]] for j in pivotal_rows],
        conditional=True,
    )
    exclusions = {j for j, i in enumerate(active) if i in expired}
    minimum, node = affordable(
        allowed, [fees[i] for i in active], report["remaining"], exclusions
    )
    report["minimum_worst_cost"] = minimum
    if not node:
        return dict(
            report,
            reason="unavailable_evidence"
            if minimum is None
            else "insufficient_worst_case_budget",
        )
    total, worst, choice, decision = node
    report.update(
        expected_remaining_cost=str(Fraction(total, len(values))),
        worst_remaining_cost=worst,
    )
    if choice < 0:
        switched = max(
            sum(x != y for x, y in zip(group[win], group[decision], strict=True))
            for group, win in zip(identities, winners, strict=True)
        )
        return dict(
            report,
            mode="stop",
            decision=names[decision],
            reason="common_choice_under_promise",
            max_sources_with_changed_value=switched,
        )
    i = active[choice]
    return dict(
        report,
        mode="check",
        reason="lowest_expected_cost_under_cap",
        next=dict(id=ids[i], fee=fees[i], possible=table[i]),
    )
