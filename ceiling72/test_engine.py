"""Brute-force controls for both optimizations and the stateless public API."""

import json
from itertools import product, combinations
from pathlib import Path
from random import Random
import unittest
from .advisor import advise
from .engine import solve
from .gain import decide


def request(k="example"):
    return json.loads(Path(__file__).with_name(k + ".json").read_bytes())


def after(x, gains, losses, kind="checked"):
    d = advise(x)
    e = dict(d["next"], contract=d["contract"], state=kind, gained=gains, lost=losses)
    return dict(x, history=x["history"] + [e])


class Tests(unittest.TestCase):
    def test_price(self):
        x = request("price")
        d = advise(x)
        self.assertEqual(d["mode"], "skip")
        self.assertEqual(d["fallback"]["plan"], ["north"])
        self.assertEqual(d["fallback"]["rival"], ["east"])
        self.assertEqual(d["best_net"], 0)
        self.assertIs(d["authority"], False)
        self.assertEqual(advise(dict(x, training_fee=1))["mode"], "review")

    def test_history(self):
        x = request()
        a = advise(x)
        self.assertEqual(a["next"]["id"], "wide")
        self.assertEqual(advise(after(x, 2, 0))["selected"], ["large"])
        self.assertEqual(advise(after(x, 0, 1))["selected"], [])
        b = advise(after(x, 0, 0, "unparsed"))
        self.assertEqual((b["unparsed"], b["spent"], b["mode"]), (["wide"], 1, "stop"))
        self.assertEqual(advise(after(x, 1, 0))["next"]["id"], "narrow")

    def test_budget(self):
        x = request()
        self.assertEqual(advise(dict(x, budget=0))["reason"], "budget")
        self.assertEqual(advise(dict(x, limit=0, budget=0))["mode"], "stop")
        self.assertEqual(advise(dict(x, current=False))["mode"], "review")
        self.assertEqual(advise(dict(x, reviewed=False))["next"], None)
        x["targets"] = [dict(id="single", remaining=2)]
        x["objective"] = "value"
        self.assertEqual(advise(x)["mode"], "skip")
        self.assertEqual(advise(dict(x, objective="reproduce"))["mode"], "ask")

    def test_only_profitable_result_exceeds_budget(self):
        x = dict(
            request(),
            budget=1,
            targets=[dict(id="work", remaining=5)],
            objective="value",
            batches=[dict(id=i, digest=i * 64, missed=2, kept=2) for i in "abc"],
        )
        r = advise(x)
        self.assertEqual((r["best_net"], r["best_net_within_budget"]), (1, -1))
        self.assertEqual((r["mode"], r["next"], r["selected"]), ("skip", None, []))
        self.assertEqual(r["reason"], "cannot_strictly_pay_within_budget")
        self.assertEqual(advise(dict(x, budget=3))["mode"], "ask")
        # If any fixed deployment is required, the empty one is still possible.
        x["objective"] = "reproduce"
        self.assertEqual(advise(x)["mode"], "ask")
        x["targets"][0]["remaining"] = 10
        r = advise(x)
        self.assertEqual(
            (r["mode"], r["reason"], r["next"]), ("review", "budget", None)
        )
        self.assertIsNone(r["best_net_within_budget"])
        self.assertEqual(r["minimum_additional_calls"], 2)
        self.assertEqual(r["worst_case_additional_calls"], 3)
        self.assertEqual(advise(dict(x, budget=2))["mode"], "ask")
        x["batches"].append(dict(id="d", digest="d" * 64, missed=2, kept=2))
        paid = after(dict(x, budget=2), 0, 0, "unparsed")
        r = advise(paid)
        self.assertEqual((r["spent"], r["remaining"], r["mode"]), (1, 1, "review"))

    def test_budget_bounds_by_enumeration(self):
        # Enumerate observation trees, grouping histories by what the observer
        # can distinguish. Price each resolved leaf against all target corners.
        rng = Random(7231)
        for case in range(32):
            protected = bool(case % 2)
            batches = [
                dict(id=i, digest=i * 64,
                     missed=rng.randrange(3), kept=rng.randrange(3))
                for i in "abc"
            ]
            counts = [rng.randrange(8) for i in range(3)]
            targets = [dict(id=str(j), remaining=n) for j, n in enumerate(counts)]
            limit = rng.randrange(4)
            gains = [
                range(0 if protected else -b["kept"], b["missed"] + 1)
                for b in batches
            ]
            eligible = sum(len(g) - 1 for g in gains)
            worlds = {}
            for replies in product(*gains):
                order = sorted(range(3), key=lambda j: -counts[j])
                selected = [j for j in order if counts[j] * sum(replies) > eligible]
                worlds[replies] = tuple(sorted(selected[:limit]))
            x = dict(
                request(), protected=protected, batches=batches,
                targets=targets, limit=limit,
            )
            fallback = [int(i) for i in advise(x)["fallback"]["plan"]]
            outcomes = list(
                product(*[(-1 if protected else -n - 1, n - 1) for n in counts])
            )
            leaves = []

            def tree(states, unread):
                choices = {worlds[s] for s in states}
                if len(choices) == 1:
                    plan = choices.pop()
                    cost = 3 - len(unread)
                    net = max(
                        sum(v[j] for j in plan) - sum(v[j] for j in fallback) - cost
                        for v in outcomes
                    )
                    leaves.append((cost, net))
                    return 0
                worst = []
                for i in unread:
                    branches = {}
                    for s in states:
                        branches.setdefault(s[i], []).append(s)
                    cost = max(tree(b, unread - {i}) for b in branches.values())
                    worst.append(1 + cost)
                return min(worst)

            guaranteed = tree(worlds, {0, 1, 2})
            for budget in range(4):
                ceiling = max((v for c, v in leaves if c <= budget), default=None)
                for objective in ("reproduce", "value"):
                    report = advise(dict(x, budget=budget, objective=objective))
                    self.assertEqual(report["best_net_within_budget"], ceiling)
                    self.assertEqual(report["minimum_additional_calls"], min(leaves)[0])
                    self.assertEqual(report["worst_case_additional_calls"], guaranteed)
                    if guaranteed == 0:
                        self.assertEqual(report["mode"], "stop")
                    elif objective == "value" and (ceiling is None or ceiling <= 0):
                        self.assertEqual(report["mode"], "skip")
                    elif ceiling is None:
                        self.assertEqual(report["mode"], "review")
                    else:
                        self.assertEqual(report["mode"], "ask")

    def test_no_drift(self):
        x = after(request(), 2, 0)
        for kwargs in (
            dict(limit=0),
            dict(protected=True),
            dict(scope="stale"),
            dict(budget=8),
            dict(targets=x["targets"][::-1]),
            dict(batches=x["batches"][::-1]),
            dict(history=x["history"] * 2),
        ):
            with self.assertRaises(ValueError):
                advise(dict(x, **kwargs))
        for kwargs in (
            dict(state="unparsed"),
            dict(gained=5),
            dict(lost=-1),
            dict(fee=True),
            dict(contract="stale"),
            dict(digest="0" * 64),
        ):
            with self.assertRaises(ValueError):
                advise(dict(x, history=[dict(x["history"][0], **kwargs)]))
        with self.assertRaises(ValueError):
            advise(after(dict(request(), protected=True), 0, 1))

    def test_invalid(self):
        x = request("price")
        for kwargs in (
            dict(unknown=0),
            dict(limit=True),
            dict(limit=4),
            dict(targets=[]),
            dict(targets=x["targets"] * 2),
            dict(training_fee=0.1),
        ):
            with self.assertRaises(ValueError):
                advise(dict(x, **kwargs))
        x["targets"][1]["low"] = 9
        with self.assertRaises(ValueError):
            advise(x)

    def test_game(self):
        rng = Random(7207)
        for _ in range(65):
            n = rng.randrange(1, 7)
            k = rng.randrange(n + 1)
            ranges = [sorted(rng.choices(range(-5, 7), k=2)) for j in range(n)]
            subsets = [r for j in range(k + 1) for r in combinations(range(n), j)]
            worst = [-1] * len(subsets)
            for vec in product(*ranges):
                scores = [sum(vec[i] for i in r) for r in subsets]
                top = max(scores)
                worst = [max(h, top - v) for h, v in zip(worst, scores, strict=True)]
            result = solve(ranges, k)
            self.assertEqual(result["ceiling"], min(worst))
            self.assertEqual(tuple(result["plan"]), subsets[worst.index(min(worst))])

    def test_possible_totals(self):
        rng = Random(7208)
        for _ in range(60):
            ranges = [(-rng.randrange(3), rng.randrange(4)) for i in range(3)]
            n = sum(b - a for a, b in ranges)
            counts = rng.choices(range(7), k=4)
            k = rng.randrange(5)
            data = decide(counts, n, ranges, {}, k, False)

            def decision(v):
                options = [j for j, z in enumerate(counts) if z * sum(v) > n]
                return tuple(sorted(sorted(options, key=lambda j: -counts[j])[:k]))

            ways = {
                w: decision(w) for w in product(*(range(a, b + 1) for a, b in ranges))
            }
            cert = {}
            for size in range(4):
                for observed in combinations(range(3), size):
                    groups = {}
                    for w, r in ways.items():
                        key = tuple(w[i] for i in observed)
                        groups.setdefault(key, set()).add(r)
                    for outcomes in groups.values():
                        if len(outcomes) == 1:
                            cert.setdefault(next(iter(outcomes)), size)
            self.assertEqual(
                {tuple(z["plan"]): z["fewest"] for z in data["regions"]}, cert
            )

    def test_bad_bound_counterexample(self):
        x = request("price")
        self.assertEqual(advise(x)["mode"], "skip")
        # A single omitted possibility invalidates the price argument.
        x["targets"][1]["high"] = 6
        self.assertEqual(advise(x)["mode"], "review")
