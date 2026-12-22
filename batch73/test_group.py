"""Check both sides of each answer and independently reconstruct all possible worlds."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
from math import prod
import json
from pathlib import Path
from unittest import TestCase
from .advisor import advise, _plan


def example():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def record(q, answer):
    a = advise(q)
    q["history"].append(dict(a["next"], result=answer))
    return advise(q)


class Checks(TestCase):
    def test_exact_triple_inside_larger_batch(self):
        # A triple can use both spare checks. Extending it by three single
        # checks must leave its original 2.29 robust bound attainable.
        rates = [(74, 71), (77, 62), (99, 99)] + [(1, 0)] * 3
        items = [
            dict(id=str(i), digest=str(i) * 64, estimate=p, floor=f)
            for i, (p, f) in enumerate(rates)
        ]
        q = dict(example(), items=items, limit=8)
        plan = advise(q)["plan"]
        self.assertEqual(plan["source"], "mixed")
        self.assertEqual(plan["upper"], "529/100")
        self.assertEqual(plan["comparisons"]["nominal"]["upper"], "531/100")
        self.assertEqual(plan["comparisons"]["floors"]["upper"], "531/100")
        bills = {}
        expected = 0
        for truth in product((False, True), repeat=6):
            task = dict(q, history=[])
            a = advise(task)
            while a["mode"] == "ask":
                yes = all(truth[int(k)] for k in a["next"]["ids"])
                a = record(task, "pass" if yes else "fail")
                self.assertLessEqual(len(task["history"]), 8)
            self.assertEqual(a["mode"], "done")
            passed = [str(k) for k in range(6) if truth[k]]
            self.assertEqual(a["established_pass"], passed)
            bill = len(task["history"])
            bills[truth] = bill
            mass = prod(
                Fraction(p if truth[i] else 100 - p, 100)
                for i, (p, _) in enumerate(rates)
            )
            expected += bill * mass
            # The robust certificate caps every realized path, independently
            # of the compact tree's cost table.
            self.assertLessEqual(
                bill, 4 + sum(v for i, v in enumerate([3, 1, 4]) if not truth[i])
            )
        self.assertEqual(max(bills.values()), plan["depth"])
        self.assertEqual(expected, Fraction(plan["expected"]))
        self.assertEqual(expected, Fraction(2490349, 500000))
        # A joint distribution with exactly the supplied lower bounds attains
        # the upper bound. Its four outcomes are independent of planner internals.
        joint = {3: 1, 5: 38, 6: 29, 7: 32}
        attained = sum(
            Fraction(mass, 100) * bills[tuple(bool(mask & (1 << i)) for i in range(6))]
            for mask, mass in joint.items()
        )
        self.assertEqual(attained, Fraction(plan["upper"]))

    def test_legacy_large_batch(self):
        rates = [(74, 71), (77, 62), (99, 99), (1, 0)]
        items = [
            dict(id=str(i), digest=str(i) * 64, estimate=p, floor=f)
            for i, (p, f) in enumerate(rates)
        ]
        q = dict(example(), items=items, limit=6)
        first = advise(q)["next"]
        self.assertEqual(first["ids"], ["0", "1", "2"])
        # Frozen request and terminal receipt from the original release.
        old = "d015e35fe3e5b0349ca40ddfdd417f11b980213a71f79f4de916b45a8d45cf5a"
        self.assertNotEqual(first["contract"], old)
        q["history"] = [
            dict(contract=old, previous=old, ids=["0", "2"], fee=1, result="pass")
        ]
        a = advise(q)
        while a["mode"] == "ask":
            a = record(q, "pass")
        self.assertEqual(a["mode"], "done")
        self.assertEqual(a["plan"]["upper"], "331/100")
        self.assertEqual(
            a["receipt"],
            "c39aaa9807c09ae1cdd326a4fe2abb72e74d2fc13df890f799aff2a7d8f43d62",
        )
        q["history"][0] = dict(first, result="pass")
        with self.assertRaises(ValueError):
            advise(q)

    def test_follow_up(self):
        q = example()
        a = advise(q)
        self.assertEqual(a["next"]["ids"], ["parser", "report"])
        self.assertEqual(a["plan"]["source"], "compact")
        self.assertEqual(Fraction(a["plan"]["upper"]), Fraction(19, 10))
        self.assertEqual(Fraction(a["plan"]["expected"]), Fraction(249, 200))
        self.assertEqual(a["plan"]["depth"], 3)
        self.assertEqual(
            record(deepcopy(q), "pass")["established_pass"], ["parser", "report"]
        )
        b = record(q, "fail")
        self.assertEqual(b["unresolved"], ["parser", "report"])
        self.assertEqual(b["next"]["ids"], ["report"])
        self.assertEqual(b["next"]["previous"], b["receipt"])
        c = record(deepcopy(q), "pass")
        self.assertEqual(c["mode"], "done")
        self.assertEqual(c["established_fail"], ["parser"])
        self.assertEqual(c["spent"], 2)
        d = record(q, "fail")
        self.assertEqual(d["next"]["ids"], ["parser"])
        self.assertEqual(d["established_fail"], ["report"])
        self.assertEqual(record(q, "fail")["established_fail"], ["parser", "report"])

    def test_decline(self):
        q = example()
        for k in ("current", "reviewed"):
            a = advise(dict(q, **{k: False}))
            self.assertEqual(a["mode"], "review")
            self.assertIsNone(a["next"])
        self.assertEqual(advise(dict(q, full_report=True))["mode"], "skip")
        for cap in (0, 1):
            self.assertEqual(
                advise(dict(q, limit=cap))["reason"], "insufficient_budget"
            )
        self.assertEqual(advise(dict(q, limit=2))["reason"], "individual_only")
        for item in q["items"]:
            item["floor"] = 0
        self.assertEqual(advise(q)["next"]["ids"], ["parser"])
        self.assertEqual(advise(q)["plan"]["upper"], "2")

    def test_unknown(self):
        q = example()
        record(q, "fail")
        a = record(q, "unavailable")
        self.assertEqual((a["mode"], a["spent"], a["remaining"]), ("review", 2, 1))
        self.assertIsNone(a["next"])
        self.assertNotIn("established_fail", a)
        self.assertEqual(a["contract"], q["history"][-1]["contract"])
        self.assertNotEqual(a["receipt"], q["history"][-1]["previous"])
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"] + [q["history"][0]]))

    def test_schema(self):
        q = example()
        for changes in (
            dict(scope="../"),
            dict(limit=True),
            dict(limit=5),
            dict(extra=True),
            dict(current=1),
            dict(reviewed=None),
            dict(items=[]),
            dict(history=[{}]),
            dict(full_report=0),
            dict(history=None),
        ):
            with self.assertRaises(ValueError):
                advise(dict(q, **changes))
        for changes in (
            dict(id="REPORT"),
            dict(estimate=100),
            dict(floor=-1),
            dict(estimate=0),
            dict(floor=96),
            dict(digest="0" * 63),
            dict(digest="b" * 64),
            dict(digest="A" * 64),
            dict(estimate=True),
            dict(floor=30.0),
        ):
            v = deepcopy(q)
            v["items"][0].update(changes)
            with self.assertRaises(ValueError):
                advise(v)

    def test_crossed_evidence(self):
        q = example()
        record(q, "fail")
        record(q, "pass")
        for changes in (
            dict(scope="new"),
            dict(limit=4),
            dict(full_report=True),
            dict(history=q["history"][::-1]),
            dict(items=q["items"][::-1]),
            dict(history=q["history"] + [q["history"][1]]),
        ):
            with self.assertRaises(ValueError):
                advise(dict(q, **changes))
        for k, v in (
            ("contract", ""),
            ("previous", ""),
            ("ids", ["parser"]),
            ("fee", True),
            ("result", "true"),
            ("extra", 1),
            ("fee", 0),
        ):
            t = deepcopy(q)
            t["history"][1][k] = v
            with self.assertRaises(ValueError):
                advise(t)
        for k, v in (("digest", "c" * 64), ("estimate", 94), ("floor", 29)):
            t = deepcopy(q)
            t["items"][0][k] = v
            with self.assertRaises(ValueError):
                advise(t)

    def test_cached_data(self):
        _plan.cache_clear()
        q = example()
        a = advise(q)
        a["plan"]["parts"][0]["certificate"]["penalties"].clear()
        q["scope"] = "other"
        q["items"][0].update(id="new", digest="d" * 64)
        b = advise(q)
        self.assertEqual(_plan.cache_info().hits, 1)
        self.assertNotEqual(b["contract"], a["contract"])
        self.assertEqual(b["next"]["ids"], ["new", "report"])
        self.assertEqual(b["plan"]["parts"][0]["certificate"]["penalties"], ["1", "2"])

    def test_six(self):
        items = [
            dict(id=str(j), digest=str(j) * 64, estimate=90, floor=80) for j in range(6)
        ]
        worlds = list(product((False, True), repeat=6))
        for cap in (6, 7, 8):
            for truth in worlds:
                q = dict(example(), items=items, limit=cap)
                possible = worlds
                for step in range(cap + 1):
                    a = advise(q)
                    self.assertIs(a["authority"], False)
                    self.assertTrue(a["advisory_only"])
                    self.assertEqual(a["spent"], step)
                    self.assertEqual(a["remaining"], cap - step)
                    self.assertEqual(a["possible"], len(possible))
                    for bit, field in (
                        (True, "established_pass"),
                        (False, "established_fail"),
                    ):
                        self.assertEqual(
                            a[field],
                            [
                                str(j)
                                for j in range(6)
                                if all(v[j] == bit for v in possible)
                            ],
                        )
                    if a["mode"] == "done":
                        self.assertEqual(possible, [truth])
                        self.assertEqual(a["unresolved"], [])
                        self.assertIsNone(a["next"])
                        break
                    self.assertEqual(a["mode"], "ask")
                    ids = list(map(int, a["next"]["ids"]))
                    reply = all(truth[j] for j in ids)
                    rows = [v for v in possible if all(v[j] for j in ids) == reply]
                    self.assertLess(len(rows), len(possible))
                    possible = rows
                    q["history"].append(
                        dict(a["next"], result="pass" if reply else "fail")
                    )
                else:
                    self.fail("over budget")
