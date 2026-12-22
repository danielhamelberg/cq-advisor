"""Enumerate every permitted combination on independent small problems."""

import json
from itertools import product
from random import Random
from pathlib import Path
import unittest
from .engine import advise, analyze


def sample():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def verify_all():
    r = Random(7024)
    comparisons = worlds = 0
    for _ in range(90):
        n = r.randint(1, 5)
        width = r.randint(1, 6)

        def block(low, hi):
            return [
                [
                    [r.randint(-6, 6) for _ in range(width)]
                    for j in range(r.randint(low, hi))
                ]
                for i in range(n)
            ]

        a, b = block(1, 2), block(0, 2)
        p = r.randrange(width)
        data = []
        for v in product(
            *[
                [(0, y) for y in row] + [(1, z) for z in other]
                for row, other in zip(a, b)
            ]
        ):
            s = [sum(col) for col in zip(*(e[1] for e in v))]
            data.append((sum(x for x, _ in v), s.index(max(s)), max(s) - s[p]))
        worlds += len(data)
        for k in range(n + 1):
            comparisons += 1
            q = analyze(p, a, b, k)
            assert q["plan_stable"] == all(j == p for i, j, z in data if i <= k)
            assert q["maximum_loss"] == max(z for i, j, z in data if i <= k)
            assert q["first_change"] == min(
                (i for i, j, z in data if j != p), default=None
            )
            assert q["first_loss"] == min(
                (i for i, j, z in data if z > 0), default=None
            )
    return dict(cases=90, comparisons=comparisons, worlds=worlds)


class Tests(unittest.TestCase):
    def test_examples(self):
        x = sample()
        changed = advise(x)
        fixed = advise(dict(x, limit=0))
        self.assertEqual(changed["first_change"], 1)
        self.assertEqual(changed["within_limit"]["exceptional"], ["west"])
        self.assertEqual(changed["maximum_loss"], 15)
        self.assertTrue(fixed["plan_stable"])
        self.assertFalse(fixed["authority"])
        self.assertIsNone(fixed["within_limit"])

    def test_enumerated(self):
        self.assertEqual(verify_all()["cases"], 90)

    def test_ties(self):
        v = analyze(1, [[[0, 1]]], [[[1, 1]]], 1)
        self.assertTrue(v["value_preserved"])
        self.assertFalse(v["plan_stable"])
        self.assertIsNone(v["first_loss"])
        self.assertEqual(v["first_witness"]["scores"], [1, 1])

    def test_duplicate_and_stale(self):
        x = sample()
        r = advise(x)
        x["sources"][0]["exceptional"].extend([[0, 12, 6], [9, 0, 6]])
        self.assertEqual(advise(x), r)
        for bad in (dict(x, current=False), dict(x, reviewed=False)):
            self.assertEqual(advise(bad)["mode"], "review")
            self.assertNotIn("plan_stable", advise(bad))

    def test_reject(self):
        x = sample()
        for bad in (
            {},
            dict(x, plans=["a", "a"]),
            dict(x, limit=True),
            dict(x, scope="."),
            dict(x, sources=x["sources"] * 2),
            dict(x, extra=True),
        ):
            with self.assertRaises(ValueError):
                advise(bad)
