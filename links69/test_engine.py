"""Exhaustive references for the two solvers and controls for the trust boundary."""

import json
from itertools import permutations
from math import prod
from pathlib import Path
from random import Random
import unittest
from .api import advise
from .engine import solve
from .value import evaluate


def brute(records, values):
    n = len(values)
    mass = sum(records.values())
    counts = [
        {
            j: sum(w for p, w in records.items() if p[i] == j)
            for j in sorted({p[i] for p in records})
        }
        for i in range(n)
    ]

    def score(p):
        return sum(values[i] * counts[i][j] for i, j in enumerate(p))

    plan = min(records, key=lambda p: (-score(p), p))
    return dict(total=mass, marginals=counts, utility=score(plan), plan=plan)


def sample():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def observation(d, target="total", row="line", fee=1):
    res = dict(
        id=row,
        contract=advise(d)["contract"],
        fee=fee,
        state="verified" if target else "expired",
    )
    if target:
        res["label"] = target
    return res


class TestAssignment(unittest.TestCase):
    def test_all_forced_solutions_and_posteriors(self):
        rng = Random(6904)
        for n in range(1, 7):
            for rep in range(14):
                weights = [
                    {
                        j: rng.randrange(1, 6)
                        for j in range(n)
                        if i == j or rng.random() < 0.62
                    }
                    for i in range(n)
                ]
                values = [rng.randrange(1, 7) for _ in range(n)]
                pins = [(0, 0)] if rep % 3 == 0 else []
                pool = [
                    p
                    for p in permutations(range(n))
                    if all(p[i] == j for i, j in pins)
                    and all(j in weights[i] for i, j in enumerate(p))
                ]

                def additive(p):
                    return sum(weights[i][j] for i, j in enumerate(p))

                def best(candidates):
                    r = min(candidates, key=lambda p: (-additive(p), p))
                    return additive(r), r

                optimum, forced = solve(weights, pins, True)
                self.assertEqual(optimum, best(pool))
                mass = {p: prod(weights[i][j] for i, j in enumerate(p)) for p in pool}
                actual = evaluate(weights, values, pins)
                options = actual.pop("options")
                self.assertEqual(actual, brute(mass, values))
                expected = set()
                for i, row in enumerate(actual["marginals"]):
                    self.assertEqual(i in options, len(row) > 1)
                    total = 0
                    for j in row:
                        expected.add((i, j))
                        subset = {p: w for p, w in mass.items() if p[i] == j}
                        self.assertEqual(forced[i, j], best(subset))
                        if i in options:
                            branch = brute(subset, values)
                            total += branch["utility"]
                            branch.pop("marginals")
                            self.assertEqual(options[i]["branches"][j], branch)
                    if i in options:
                        self.assertEqual(options[i]["gain"], total - actual["utility"])
                self.assertEqual(set(forced), expected)

    def test_binding_a_verified_answer_can_make_repair_expensive(self):
        w = [
            {0: 12, 1: 1},
            {1: 1, 2: 1, 3: 1, 4: 1},
            *[{i: 1, 0: 1} for i in range(2, 5)],
        ]
        a = evaluate(w, [1, 1, 100, 100, 100])
        # Direct utility sums over four feasible worlds with masses 12, 1, 1, 1.
        self.assertEqual(a["utility"], 4224)
        self.assertEqual(
            [x["utility"] for x in a["options"][0]["branches"].values()], [3624, 504]
        )
        self.assertEqual((a["total"], a["options"][0]["gain"]), (15, -96))
        q = dict(
            sample(),
            labels=list("abcde"),
            rows=[
                dict(
                    id=str(i),
                    price=(1 if i == 0 else 5),
                    value=v,
                    weights={"abcde"[j]: n for j, n in w[i].items()},
                )
                for i, v in enumerate([1, 1, 100, 100, 100])
            ],
        )
        out = advise(q)
        self.assertEqual(out["mode"], "stop")
        self.assertEqual(out["options"][0]["gain"], "-32/5")

    def test_infeasible_and_invalid(self):
        for weights in ([{0: 1}, {0: 1}], [{1: 1}], [{0: 0}], [{0: True}], [{}] * 11):
            with self.assertRaises(ValueError):
                evaluate(weights, [1] * len(weights))
        with self.assertRaises(ValueError):
            solve([{1: 1}, {1: 1}])
        with self.assertRaises(ValueError):
            solve([{0: 1}, {1: 1}], [(0, 0), (0, 0)])

    def test_overlapping_cycles(self):
        q = sample()
        start = advise(q)
        self.assertEqual(start["next"], dict(id="line", fee=1, net="71/9"))
        self.assertFalse(start["authority"])
        self.assertEqual(start["forced"], ["amount"])
        for branch in start["options"][1]["returns"]:
            case = dict(q, history=[observation(q, branch["label"])])
            reply = advise(case)
            self.assertEqual(reply["mode"], "stop")
            self.assertEqual(reply["proposal"], branch["proposal"])
            self.assertEqual(reply["reason"], "unique_under_constraints")
            self.assertEqual(reply["spent"], 1)

    def test_expired_loses_budget_and_no_vote(self):
        q = sample()
        result = advise(dict(q, history=[observation(q, None)]))
        self.assertEqual(result["spent"], 1)
        self.assertEqual(result["proposal"], advise(q)["proposal"])
        self.assertEqual(result["next"]["id"], "sum")
        self.assertNotIn("line", [r["id"] for r in result["options"]])

    def test_stale_and_conflicting(self):
        q = sample()
        first = observation(q)
        saved = dict(q, history=[first])
        for bad in (
            dict(saved, current=False),
            dict(saved, reviewed=False),
            dict(saved, scope="v2"),
            dict(saved, budget=2),
            dict(saved, history=[dict(first, fee=2)]),
            dict(saved, history=[first, first]),
            dict(saved, history=[observation(q, "cost")]),
            dict(saved, history=[first, observation(q, "total", "sum", 2)]),
        ):
            result = advise(bad)
            self.assertEqual(result["mode"], "review")
            self.assertIsNone(result["next"])
            self.assertNotIn("proposal", result)
            self.assertGreaterEqual(result["spent"], 1)

    def test_ties_and_zero_value(self):
        q = dict(
            sample(),
            labels=["a", "b"],
            rows=[
                dict(id=k, price=1, value=2, weights=dict(a=1, b=1)) for k in ("v", "u")
            ],
        )
        self.assertEqual(advise(q)["ties"], ["v", "u"])
        self.assertEqual(advise(q)["next"]["id"], "v")
        q["rows"][0]["price"] = q["rows"][1]["price"] = 2
        self.assertEqual(advise(q)["mode"], "stop")
        self.assertEqual(advise(dict(q, budget=0))["options"], [])

    def test_malformed(self):
        q = sample()
        for bad in (
            {},
            dict(q, extra=1),
            dict(q, budget=True),
            dict(q, labels=["a"] * 4),
            dict(q, history=[{}]),
            dict(q, rows=q["rows"] * 3),
            dict(q, scope="../x"),
            dict(q, reviewed=1),
        ):
            with self.assertRaises(ValueError):
                advise(bad)
        q["rows"][0]["weights"]["quantity"] = 1.5
        with self.assertRaises(ValueError):
            advise(q)
