"""Check a recorded one-to-one revision. No execution, approvals or hidden inputs."""

import re
from guard74.advisor import digest, label
from .engine import Feasible, exchange, require


def validate(q):
    flags = {"current", "reviewed", "full_report", "bijective"}
    require(
        type(q) is dict
        and set(q) == flags | {"scope", "budget", "items", "offers", "history"}
    )
    require(all(type(q[k]) is bool for k in flags) and label(q["scope"]))
    require(type(q["budget"]) is int and 0 <= q["budget"] <= 36864)
    rows, offers, log = q["items"], q["offers"], q["history"]
    require(type(rows) is list and 1 <= len(rows) <= 512)
    require(type(offers) is list and len(offers) <= 4096)
    require(type(log) is list and len(log) <= len(offers))
    ids, targets, pins = {}, {}, set()
    for i, row in enumerate(rows):
        require(type(row) is dict and set(row) == {"id", "target", "digest"})
        require(label(row["id"]) and label(row["target"]))
        ids[row["id"]] = i
        targets[row["target"]] = i
        pin = row["digest"]
        require(type(pin) is str and re.fullmatch("[0-9a-f]{64}", pin))
        pins.add(pin)
    require(
        len({x.lower() for x in ids})
        == len({x.lower() for x in targets})
        == len(pins)
        == len(rows)
    )
    pairs = []
    for p in offers:
        require(type(p) is list and len(p) == 2 and all(label(s) for s in p))
        a, b = p
        require(a in ids and b in targets)
        pairs.append((ids[a], targets[b]))
    return rows, pairs, log


def consistent(picks, verified, rejected):
    """Can any bijection still explain all the receipts? Never publish this witness."""
    state = Feasible(picks)
    for i in verified:
        state.record(i, picks[i], True)
    for i, j in rejected:
        state.record(i, j, False)
    return state.valid


def advise(q):
    rows, pairs, log = validate(q)
    out = dict(mode="review", authority=False, advisory_only=True, next=None)
    if not all(q[k] for k in ("current", "reviewed", "bijective")):
        return dict(out, reason="check_scope")
    if q["full_report"]:
        require(not log)
        return dict(out, mode="skip", reason="prefer_full_report")
    contract = digest({"swap_v1": {k: v for k, v in q.items() if k != "history"}})
    previous = contract
    count = 0
    feasible = Feasible(range(len(rows)))

    # Paid 0.30.0 checks form a prefix. Once an impossible offer has been
    # skipped we cannot switch back to billing one later in the same log.
    legacy_prefix = True

    def skip(i, j):
        nonlocal legacy_prefix
        if not feasible.valid or feasible.supports(i, j):
            return False
        if legacy_prefix and count < len(log):
            recorded = log[count]
            require(type(recorded) is dict)
            if (recorded.get("id"), recorded.get("target")) == (
                rows[i]["id"],
                rows[j]["target"],
            ):
                return False
        legacy_prefix = False
        return True

    def request(i, j):
        return dict(
            contract=contract,
            previous=previous,
            id=rows[i]["id"],
            target=rows[j]["target"],
            fee=9,
        )

    def respond(i, j):
        nonlocal previous, count
        if count == len(log):
            return None
        require(feasible.valid)
        entry = log[count]
        ask = request(i, j)
        require(type(entry) is dict and set(entry) == set(ask) | {"result"})
        require(
            type(entry["fee"]) is int and all(entry[k] == v for k, v in ask.items())
        )
        require(entry["result"] in ("pass", "fail", "unavailable"))
        if entry["result"] != "unavailable":
            feasible.record(i, j, entry["result"] == "pass")
        previous = digest({"swap_v1": entry})
        count += 1
        return entry["result"]

    run = exchange(list(range(len(rows))), pairs, q["budget"], respond, skip)
    require(count == len(log))
    out.update(
        contract=contract,
        receipt=previous,
        spent=run["spent"],
        remaining=run["remaining"],
        reason=run["reason"],
        omitted=run["omitted"],
    )
    if run["reason"] == "missing_evidence":
        return out
    confirmed = set(run["verified_rows"])
    rejected = {(i, j) for i, j, b in run["history"] if b == "fail"}
    if not feasible.valid:
        return dict(out, reason="contradictory_evidence")
    links = [
        dict(
            id=rows[i]["id"],
            target=rows[j]["target"],
            status="confirmed"
            if i in confirmed
            else "rejected"
            if (i, j) in rejected
            else "provisional",
        )
        for i, j in enumerate(run["picks"])
    ]
    question = request(*run["target"]) if run["target"] is not None else None
    return dict(
        out,
        mode="ask" if question else "done",
        next=question,
        links=links,
        confirmed=len(confirmed),
        unconfirmed=len(rows) - len(confirmed),
        rejected_in_assignment=sum(r["status"] == "rejected" for r in links),
        exchanges=[[rows[a]["id"], rows[b]["id"]] for a, b in run["swaps"]],
    )
