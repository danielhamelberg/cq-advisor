"""Tests run in source or in the standalone extension."""

from fractions import Fraction as F
from itertools import combinations
from pathlib import Path
from random import Random
import json
import unittest
from .consult import advise


def request():
    base = Path(__file__).resolve().parent
    example = (
        base / "consult.json"
        if base.name == "addon60"
        else base.parent / "examples" / "consult.json"
    )
    return json.loads(example.read_bytes())


def independent(d):
    # Enumerate call sets and leave-one-source scenarios without using the selector.
    groups = {h["source"] for h in d["history"]}
    scores = []
    for omit in groups:
        merits = []
        for src in groups - {omit}:
            r = [x for x in d["history"] if x["source"] == src]
            merits.append(
                F(
                    sum(
                        d["unit_value"] * x["gain"] - d["loss_price"] * x["loss"]
                        for x in r
                    ),
                    sum(x["possible"] for x in r),
                )
            )
        scores.append(sum(merits) / len(merits))
    v = (
        min(scores) * (10000 - d["shift_bps"]) - d["loss_price"] * d["shift_bps"]
    ) / 10000
    fixed = d["overhead"] + F(
        d["history_share_bps"] * sum(x["acquisition"] for x in d["history"]), 10000
    )
    best = 0
    for n in range(1, len(d["batches"]) + 1):
        if n * d["reserve"] > d["budget"] or n > d["max_calls"]:
            break
        for items in combinations(d["batches"], n):
            if any(j["source"] in groups for j in items):
                continue
            val = (
                sum(j["possible"] for j in items) * v
                - sum(j["estimate"] for j in items)
                - fixed
            )
            best = max(best, val)
    return best


class Test(unittest.TestCase):
    def test_decision(self):
        a = advise(request())
        self.assertEqual(a["selected"], ["largest", "urgent"])
        self.assertTrue(a["advisory_only"] and a["provisional"])
        self.assertFalse(a["authority"])
        self.assertEqual(a["reserved"], 200)
        self.assertEqual(a["estimated"], 104)
        self.assertEqual(F(a["projected_net"]), independent(request()))

    def test_fixed_and_price(self):
        d = request()
        d["batches"] = d["batches"][:1]
        self.assertEqual(advise(d)["reason"], "nothing_can_change")
        self.assertEqual(
            advise(dict(request(), budget=99))["reason"], "no_affordable_slot"
        )
        self.assertEqual(
            advise(dict(request(), overhead=100000))["reason"],
            "even_perfect_gain_too_small_at_estimated_price",
        )
        self.assertEqual(
            advise(dict(request(), shift_bps=10000))["reason"], "no_positive_margin"
        )

    def test_review(self):
        for k in ("current", "complete", "reviewed"):
            self.assertEqual(advise(dict(request(), **{k: False}))["mode"], "review")
        for field, value in (("scope", "wrong"), ("verified", False)):
            d = request()
            d["history"][0][field] = value
            self.assertEqual(advise(d)["mode"], "review")
        d = request()
        d["history"] = d["history"][:2]
        self.assertEqual(advise(d)["mode"], "unresolved")

    def test_grouping(self):
        d = request()
        old = advise(d)
        d["history"] *= 2
        a = advise(d)
        for k in ("selected", "stressed", "projected_net", "acquisition"):
            self.assertEqual(a[k], old[k])
        d["history"][-1] = dict(d["history"][-1], source="rename")
        self.assertEqual(advise(d)["reason"], "conflicting_receipts")
        d = request()
        h = d["history"].pop()
        d["history"] += [
            dict(h, id=h["id"] + k, gain=2, possible=5, acquisition=6) for k in "ab"
        ]
        self.assertEqual(advise(d)["projected_net"], old["projected_net"])
        for r in d["batches"]:
            r["source"] = "west"
        self.assertEqual(advise(d)["reason"], "no_fresh_source")

    def test_bad(self):
        d = request()
        for v in (False, 0, 1.3, -1, 10**20):
            self.assertRaises(ValueError, advise, dict(d, reserve=v))
        for value in (None, [], 3, dict(d, history=None), dict(d, authority=True)):
            self.assertRaises(ValueError, advise, value)
        d["history"][0]["loss"] = 6
        self.assertRaises(ValueError, advise, d)
        d = request()
        d["batches"] *= 2
        self.assertRaises(ValueError, advise, d)

    def test_ties(self):
        d = request()
        d["max_calls"] = 1
        d["batches"] = [dict(r, possible=10, estimate=50) for r in d["batches"]]
        self.assertEqual(advise(d)["selected"], ["done"])
        d["shift_bps"] = 0
        for r in d["history"]:
            r.update(possible=10, gain=1, loss=0, acquisition=0)
        d["overhead"] = 50
        self.assertEqual(advise(d)["selected"], [])

    def test_large_exact_history(self):
        from decimal import Decimal
        from math import isqrt
        import sys

        d = request()
        sizes = []
        for n in range(999999, 950000, -2):
            if all(n % j for j in range(3, isqrt(n) + 1, 2)):
                sizes.append(n)
            if len(sizes) == 750:
                break
        d["history"] = [
            dict(d["history"][0], id=str(i), source=str(i), possible=n,
                 gain=n // 2, loss=0, acquisition=0)
            for i, n in enumerate(sizes)
        ]
        limit = sys.get_int_max_str_digits()
        out = advise(d)
        self.assertEqual(limit, sys.get_int_max_str_digits())
        self.assertEqual(out["selected"], ["largest", "urgent"])
        top, bottom = out["drop_one"].split("/")
        self.assertGreater(len(bottom), 4300)
        # Rebuild the remaining rates explicitly, removing the largest.
        expected = sum(F(100 * (n // 2), n) for n in sizes[1:]) / (len(sizes) - 1)
        self.assertEqual(F(int(Decimal(top)), int(Decimal(bottom))), expected)
        self.assertEqual(out["reserved"], 200)

    def test_reference(self):
        rng = Random(60125)
        positives = 0
        for _ in range(250):
            d = request()
            d.update(
                budget=rng.randint(0, 600),
                max_calls=rng.randint(1, 5),
                history_share_bps=rng.randint(0, 10000),
                shift_bps=rng.randint(0, 2000),
            )
            for r in d["history"]:
                r["gain"] = rng.randint(2, 9)
                r["loss"] = rng.randint(0, min(10 - r["gain"], 2))
            for j in d["batches"]:
                j.update(estimate=rng.randint(0, 100), possible=rng.randint(0, 10))
            out = advise(d)
            val = independent(d)
            self.assertEqual(val > 0, bool(out["selected"]))
            if val > 0:
                positives += 1
                self.assertEqual(F(out["projected_net"]), val)
                self.assertLessEqual(out["reserved"], d["budget"])
        self.assertTrue(10 < positives < 240)
