"""Counterfactual tests for the standalone numeric measurement queue."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path
import json
import random
import unittest
from .measure import advise
from .engine import best_test, same
from .rivals import orders


def example():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def append(d, readings, state="observed"):
    a = advise(d)
    row = a["next"]
    rec = dict(
        contract=a["contract"],
        job=row["job"],
        probe=row["probe"],
        fee=row["fee"],
        state=state,
        readings=readings,
    )
    return dict(d, history=d["history"] + [rec])


class Numeric(unittest.TestCase):
    def test_tolerance_controls_both_purchase_and_replay(self):
        # The first gap is just beyond tolerance. The second is within it.
        # Rounding the integers to binary64 first reverses both decisions.
        for value, gap, separate in (
            (10**18, 2_000_001, True),
            (10**18 + 192, 2_000_000, False),
        ):
            forecasts = [
                dict(option="A", weight=6, readings=[value]),
                dict(option="B", weight=4, readings=[value - gap]),
            ]
            d = dict(
                example(), probes=["value"], jobs=[dict(id="amount", forecasts=forecasts)]
            )
            plan = advise(d)
            self.assertEqual(plan["mode"], "check" if separate else "stop")
            if separate:
                self.assertEqual(plan["next"]["net"], "30")
            d["history"].append(
                dict(
                    contract=plan["contract"],
                    job="amount",
                    probe="value",
                    fee=10,
                    state="observed",
                    readings={"amount": value - gap},
                )
            )
            out = advise(d)
            self.assertEqual(out["spent"], 10)
            self.assertEqual(
                out["open_jobs"][0]["options"], ["B"] if separate else ["A", "B"]
            )

    def test_relative_tolerance_matches_fraction_oracle(self):
        self.assertFalse(same(None, None))
        tiny = 5e-324
        values = [0, -0.0, tiny, 1, 1.0, 10**18, 10**308, 1.7e308]
        for size in (400_000_000_000, 500_000_000_000):
            values.extend((size * tiny, (size - 1) * tiny))
        for scale in (1, 10**6, 10**100):
            for gap in (scale - 1, scale, scale + 1):
                n = 500_000_000_000 * scale - gap
                values.extend((n, float(n)))
            values.append(500_000_000_000 * scale)
        values += [-v for v in values]
        for x, y in product(values, repeat=2):
            a, b = Fraction(x), Fraction(y)
            tolerance = Fraction("2e-12") * max(abs(a), abs(b))
            self.assertEqual(same(x, y), abs(a - b) <= tolerance, (x, y))

    def test_decision(self):
        d = example()
        a = advise(d)
        self.assertFalse(a["authority"])
        self.assertEqual(
            a["next"],
            dict(
                job="summary",
                probe="spread",
                fee=10,
                expected_gain="1/2",
                expected_unavailable="0",
                net="40",
            ),
        )
        nxt = append(d, {"summary": 2})
        decision = advise(nxt)
        self.assertEqual(decision["next"]["job"], "quantity")
        self.assertEqual(decision["open_jobs"][0]["options"], ["minimum"])
        done = advise(append(nxt, {"quantity": 8}))
        self.assertEqual(
            (done["mode"], done["spent"], done["remaining"]), ("stop", 20, 0)
        )
        self.assertEqual(advise(dict(d, fee=50))["mode"], "stop")

    def test_one_price_for_batch(self):
        d = dict(example(), mode="batch")
        a = advise(d)
        self.assertIsNone(a["next"]["job"])
        self.assertEqual(a["next"]["net"], "80")
        self.assertEqual(
            advise(append(d, {"summary": 8, "quantity": 10}))["mode"], "stop"
        )
        self.assertEqual(
            advise(append(d, {"summary": 8, "quantity": None}))["next"]["probe"],
            "equal",
        )
        self.assertEqual(advise(append(d, {"summary": 8}))["mode"], "review")

    def test_history(self):
        d = example()
        for bad in [
            append(d, {"summary": 0}),
            append(d, {"quantity": 1}),
            append(d, {"summary": 5}, "withdrawn"),
            dict(append(d, {"summary": 5}), scope="new"),
            dict(append(d, {"summary": 5}), reviewed=False),
        ]:
            out = advise(bad)
            self.assertEqual((out["mode"], out["spent"]), ("review", 10))
            self.assertNotIn("next", out)
        x = append(d, {"summary": 2}, "expired")
        self.assertEqual(len(advise(x)["open_jobs"][0]["options"]), 3)
        self.assertEqual(advise(x)["spent"], 10)
        collision = advise(dict(x, history=x["history"] * 2))
        self.assertEqual((collision["reason"], collision["spent"]), ("repeat", 20))
        x["history"][0]["fee"] = 99
        self.assertEqual(advise(x)["spent"], 99)
        self.assertEqual(advise(x)["mode"], "review")

    def test_pricing_and_invalid(self):
        d = example()
        for bad in [
            dict(d, version=True),
            dict(d, fee=False),
            dict(d, limit=-1),
            dict(d, jobs=[]),
            dict(d, probes=["x", "x"]),
            dict(d, mode="go"),
            dict(d, other=0),
        ]:
            with self.assertRaises(ValueError):
                advise(bad)
        for val in (True, float("nan"), float("inf"), "1", 2**1200):
            q = deepcopy(d)
            q["jobs"][0]["forecasts"][1]["readings"][0] = val
            with self.assertRaises(ValueError):
                advise(q)

    def test_alias(self):
        d = example()
        first = advise(d)["next"]
        d["jobs"][0]["forecasts"].append(
            dict(option="duplicate", weight=5, readings=[4, 5])
        )
        self.assertEqual(advise(d)["next"], first)
        self.assertEqual(
            advise(append(d, {"summary": 5}))["open_jobs"][0]["options"],
            ["mean", "duplicate"],
        )

    def test_forecast_gain(self):
        rng = random.Random(6804)
        for _ in range(300):
            m = rng.randrange(1, 6)
            features = list(product([None, 1, 2], repeat=m))
            samples = rng.sample(features, rng.randrange(1, min(9, len(features)) + 1))
            rows = [
                (str(i), rng.randint(1, 10), list(v)) for i, v in enumerate(samples)
            ]
            by_score = sorted(rows, key=lambda k: -k[1])
            before = by_score[0][0]
            tests = []
            for j in range(m):
                hit = missing = 0
                for truth, w, vals in rows:
                    if vals[j] is None:
                        answer = before
                        missing += w
                    else:
                        answer = next(k for k, _, v in by_score if v[j] == vals[j])
                    if answer == truth:
                        hit += w
                tests.append((hit - by_score[0][1], -missing, -j))
            best = max(tests)
            actual = best_test(rows)
            self.assertEqual(actual["column"], -best[2] if best[0] else None)
            self.assertEqual(
                Fraction(actual["gain"]), Fraction(best[0], sum(q[1] for q in rows))
            )

    def test_conflicting_predictions(self):
        rows = [
            [("A", 6, [1, 7]), ("B", 5, [1, 2])],
            [("C", 9, [3, 6]), ("D", 1, [4, 5])],
            [("D", 8, [4, 5])],
        ]
        self.assertEqual(orders(["a", "b", "c"], rows, ["B", "D", "D"], 1), [(1, 0)])
        self.assertEqual(orders(["a", "b", "b"], rows, ["B", "D", "D"], 1), [(0, 1)])
        self.assertEqual(
            orders(["a", "b", "c"], rows, ["B", "D", "D"], 1, False), [(0, 1)]
        )
