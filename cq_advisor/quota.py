"""Plan scoped, whole-block checks for one threshold question. No I/O."""

from hashlib import sha256
import json
import re
from .plan import require

GOALS = {
    "any_met": (True, True),
    "all_met": (False, False),
    "none_met": (True, False),
    "any_missed": (False, True),
}
INF = 10**12
METHOD = "quota-current-blocks-v1"


def word(name):
    return type(name) is str and bool(re.fullmatch("[a-z][a-z0-9_]{0,39}", name))


def integer(v, a, b):
    return type(v) is int and a <= v <= b


def fingerprint(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def validate(source, revision, goal, target, outlets, budget):
    require(word(source) and integer(revision, 1, 10**9), "invalid scope")
    require(type(goal) is str and goal in GOALS, "unknown threshold question")
    require(
        integer(target, 1, 10**9) and integer(budget, 0, 10**9),
        "invalid goal or row budget",
    )
    require(
        type(outlets) is list and 1 <= len(outlets) <= 8, "supply one to eight outlets"
    )
    seen = set()
    for outlet in outlets:
        require(
            type(outlet) is dict
            and outlet.keys() == {"name", "blocks"}
            and word(outlet["name"])
            and outlet["name"] not in seen,
            "distinct canonical outlet names required",
        )
        seen.add(outlet["name"])
        blocks = outlet["blocks"]
        require(
            type(blocks) is list and 1 <= len(blocks) <= 16,
            "one to sixteen blocks per outlet",
        )
        for r in blocks:
            require(
                type(r) is dict
                and r.keys() in ({"units"}, {"units", "previous"})
                and integer(r["units"], 1, 10000)
                and ("previous" not in r or integer(r["previous"], 0, r["units"])),
                "invalid capacity or historical estimate",
            )


def least(mask, need):
    if need <= 0:
        return 0
    if mask.bit_length() <= need:
        return INF
    tail = mask >> need
    return need + (tail & -tail).bit_length() - 1


def prices(row, low, high, target, omit=None):
    """Minimum block volume capable of proving each outcome on some completion."""
    mask = 1
    for b, (units, _) in row.items():
        if b != omit:
            mask |= mask << units
    hit = least(mask, target - low)
    miss = least(mask, high - target + 1)
    return hit, miss


def aggregate(costs, witness):
    # Prove one qualifying witness, or disprove every such witness.
    i = 0 if witness else 1
    return min(r[i] for r in costs), sum(r[1 - i] for r in costs)


def propose(pending, low, high, goal, target, left):
    witness, positive = GOALS[goal]
    costs = [prices(row, low[i], high[i], target) for i, row in enumerate(pending)]
    yes, no = aggregate(costs, witness)
    minimum = min(yes, no)
    base = dict(
        minimum=minimum,
        answer=None,
        bounds=[[l, h] for l, h in zip(low, high, strict=True)],
    )
    if not minimum:
        return dict(
            base,
            mode="inactive",
            answer=positive if yes == 0 else not positive,
            reason="invariant_answer",
        )
    if minimum > left:
        return dict(base, mode="unresolved", reason="no_affordable_proof")
    forecast = [
        2 * low[i] + sum(expected for units, expected in row.values())
        for i, row in enumerate(pending)
    ]
    for i in sorted(range(len(pending)), key=forecast.__getitem__, reverse=witness):
        if low[i] >= target or high[i] < target:
            continue
        row = pending[i]
        for j in sorted(
            row, key=lambda b: row[b][1] / row[b][0], reverse=forecast[i] >= 2 * target
        ):
            u = row[j][0]
            if u > left:
                continue

            # At the two extremes every favorable completion is represented.
            # An interior reading cannot make proof cheaper than both extremes.
            def after(x):
                updated = costs.copy()
                updated[i] = prices(row, low[i] + x, high[i] - u + x, target, j)
                return min(aggregate(updated, witness))

            empty, full = after(0), after(u)
            if u + min(empty, full) <= left:
                return dict(
                    base,
                    mode="experiment",
                    outlet=i,
                    block=j,
                    charge=u,
                    after_zero_minimum=empty,
                    after_full_minimum=full,
                    reason="affordable_path_exists",
                )
    raise ValueError("inconsistent threshold forecast")


def recommend(source, revision, goal, target, outlets, budget, history=()):
    """Advise on one purchase. Caller authenticates the snapshot and every observation."""
    validate(source, revision, goal, target, outlets, budget)
    require(
        type(history) in (tuple, list) and len(history) <= 128,
        "invalid purchase history",
    )
    # Doubled estimates permit an exact half-capacity fallback.
    pending = [
        {
            j: (r["units"], 2 * r["previous"] if "previous" in r else r["units"])
            for j, r in enumerate(o["blocks"])
        }
        for o in outlets
    ]
    low = [0] * len(outlets)
    high = [sum(u for u, _ in row.values()) for row in pending]
    link = fingerprint([METHOD, source, revision, goal, target, outlets, budget])
    refs = []
    spent = 0
    for k in range(len(history) + 1):
        decision = propose(pending, low, high, goal, target, budget - spent)
        if decision["mode"] == "experiment":
            i, j = decision["outlet"], decision["block"]
            decision["pin"] = fingerprint([link, i, j, spent])
            decision["name"] = outlets[i]["name"]
        if k == len(history):
            return dict(
                decision,
                method=METHOD,
                advisory_only=True,
                provisional=True,
                spent=spent,
                remaining=budget - spent,
                references=refs,
                scope="Assumes a complete scoped inventory, independently verified current counts and zero to one success per row. Estimates only guide order.",
                limit="Minimum is the additional cost of a proof in the best possible case. The next check need not settle the question.",
            )
        require(decision["mode"] == "experiment", "unexpected reading after stop")
        h = history[k]
        validate_reading(h, source, revision, i, j, decision)
        u, _ = pending[i].pop(j)
        spent += u
        low[i] += h["sales"]
        high[i] -= u - h["sales"]
        refs.append(h["reference"])
        link = fingerprint([link, h])


def validate_reading(h, source, revision, i, j, decision):
    require(
        type(h) is dict
        and h.keys()
        == {"pin", "outlet", "block", "source", "revision", "sales", "reference"}
        and h["pin"] == decision["pin"]
        and h["source"] == source
        and type(h["revision"]) is int
        and h["revision"] == revision
        and type(h["outlet"]) is int
        and h["outlet"] == i
        and type(h["block"]) is int
        and h["block"] == j
        and integer(h["sales"], 0, decision["charge"])
        and type(h["reference"]) is str
        and 1 <= len(h["reference"]) <= 256
        and h["reference"].isprintable()
        and h["reference"].strip() == h["reference"],
        "invalid, stale or unavailable reading",
    )


class QuotaSession:
    """One trusted immutable snapshot, one question, full row budget.

    The caller controls each observation and the external expense ledger.
    Offers are copies. Keep the instance local to a single execution.
    For an incomplete budget use recommend instead.
    """

    def __init__(self, source, revision, goal, target, outlets, budget):
        validate(source, revision, goal, target, outlets, budget)
        self._source, self._revision = source, revision
        self._target = target
        self._witness, self._positive = GOALS[goal]
        self._budget = budget
        self._spent = 0
        self._low = [0] * len(outlets)
        self._high = []
        self._refs = []
        forecasts = []
        self._names = []
        self._plans = []
        for item in outlets:
            self._names.append(item["name"])
            blocks = item["blocks"]
            self._high.append(sum(r["units"] for r in blocks))
            expected = [
                2 * r["previous"] if "previous" in r else r["units"] for r in blocks
            ]
            forecasts.append(sum(expected))
            order = sorted(
                range(len(blocks)),
                key=lambda b: expected[b] / blocks[b]["units"],
                reverse=forecasts[-1] >= 2 * target,
            )
            self._plans.append([(b, blocks[b]["units"]) for b in reversed(order)])
        require(
            budget >= sum(self._high),
            "session needs full row budget, use quota.recommend for a smaller cap",
        )
        self._link = fingerprint(
            ["quota-live-v1", source, revision, goal, target, outlets, budget]
        )
        self._order = sorted(
            range(len(outlets)), key=forecasts.__getitem__, reverse=self._witness
        )
        self._index = 0
        self._decision = None
        if not self._witness and min(self._high) < target:
            self._finish(self._positive)
        else:
            self._next()

    def _finish(self, answer):
        self._decision = dict(mode="inactive", answer=answer, reason="invariant_answer")

    def _next(self):
        while self._index < len(self._order):
            i = self._order[self._index]
            if self._low[i] >= self._target or self._high[i] < self._target:
                if (self._low[i] >= self._target) == self._witness:
                    self._finish(self._positive)
                    return
                self._index += 1
                continue
            j, u = self._plans[i][-1]
            self._decision = dict(
                mode="experiment",
                outlet=i,
                name=self._names[i],
                block=j,
                charge=u,
                pin=fingerprint([self._link, i, j, self._spent]),
            )
            return
        self._finish(not self._positive)

    def offer(self):
        return dict(
            self._decision,
            advisory_only=True,
            provisional=True,
            spent=self._spent,
            remaining=self._budget - self._spent,
        )

    def evidence(self):
        return dict(
            source=self._source,
            revision=self._revision,
            references=list(self._refs),
            bounds=[[a, b] for a, b in zip(self._low, self._high, strict=True)],
            **self.offer(),
        )

    def observe(self, reading):
        d = self._decision
        require(d["mode"] == "experiment", "no pending observation")
        i, j = d["outlet"], d["block"]
        validate_reading(reading, self._source, self._revision, i, j, d)
        link = fingerprint([self._link, reading])
        u = d["charge"]
        self._plans[i].pop()
        self._low[i] += reading["sales"]
        self._high[i] -= u - reading["sales"]
        self._spent += u
        self._link = link
        self._refs.append(reading["reference"])
        self._next()
        return self.offer()
