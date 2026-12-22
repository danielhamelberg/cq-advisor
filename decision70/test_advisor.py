"""Check optimal prices and stopping guarantees without using an optimizer as the judge."""

from itertools import product
from random import Random
from fractions import Fraction
from pathlib import Path
import json
import unittest
from .advisor import advise, affordable
from .engine import compare, robust, best
from .tree import pivotal


def example():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def brute_cost(allowed, fees, blocked):
    # All terminating decision trees, including dominated ones.
    def enumerate_steps(states, available):
        common = allowed[states[0]]
        for x in states:
            common &= allowed[x]
        if common:
            return [(0, 0, -1)]
        out = []
        for i in sorted(available):
            left = enumerate_steps([s for s in states if s >> i & 1], available - {i})
            right = enumerate_steps(
                [s for s in states if not s >> i & 1], available - {i}
            )
            for a, b in product(left, right):
                out.append(
                    (fees[i] * len(states) + a[0] + b[0], fees[i] + max(a[1], b[1]), i)
                )
        return out

    return enumerate_steps(list(range(len(allowed))), set(range(len(fees))) - blocked)


def observation(d, values=None):
    a = advise(d)
    row = dict(contract=a["contract"], state="expired", fee=1, id="west")
    if values is not None:
        row.update(state="verified", values=values)
    return row


class Tests(unittest.TestCase):
    def test_exact_costs(self):
        r = Random(7020)
        for n in range(1, 5):
            for rep in range(14):
                allowed = [r.randint(1, 7) for _ in range(1 << n)]
                prices = [r.randint(1, 3) for _ in range(n)]
                blocked = {0} if rep % 4 == 0 else set()
                scripts = brute_cost(allowed, prices, blocked)
                for budget in range(sum(prices) + 1):
                    floor, node = affordable(allowed, prices, budget, blocked)
                    valid = [x for x in scripts if x[1] <= budget]
                    self.assertEqual(
                        root := min((x[1] for x in scripts), default=None), floor
                    )
                    self.assertEqual(
                        None if node is None else node[:3], min(valid, default=None)
                    )
                    if root is not None:
                        self.assertEqual(bool(node), budget >= root)

    def test_counterfactual(self):
        r = Random(7021)
        for _ in range(32):
            table = [
                [[r.randint(-3, 4) for _ in range(5)] for _ in range(r.randint(1, 3))]
                for _ in range(4)
            ]
            worlds = list(product(*table))
            values = [[sum(a) for a in zip(*world)] for world in worlds]
            regrets = [max(max(u) - u[i] for u in values) for i in range(5)]
            self.assertEqual(robust(table)["losses"], regrets)
            for i in range(5):
                proof = compare(table, i)
                self.assertEqual(
                    proof["stable"], all(u.index(max(u)) == i for u in values)
                )
                self.assertEqual(proof["regret"], regrets[i])

    def test_reference_switch(self):
        d = example()
        a = advise(d)
        self.assertEqual(a["next"]["id"], "west")
        self.assertEqual(Fraction(a["expected_remaining_cost"]), Fraction(5, 2))
        self.assertEqual(a["worst_remaining_cost"], 4)
        self.assertIsNone(a["decision"])
        x = advise(dict(d, history=[observation(d, [0, 12, 6])]))
        self.assertEqual((x["decision"], x["spent"], x["remaining"]), ("late", 1, 3))
        y = advise(dict(d, history=[observation(d, [9, 0, 6])]))
        self.assertEqual(y["next"]["id"], "east")
        self.assertEqual(y["worst_remaining_cost"], 3)
        self.assertEqual(
            advise(dict(d, budget=3))["reason"], "insufficient_worst_case_budget"
        )

    def test_alias(self):
        d = example()
        result = advise(d)
        d["sources"][0]["outcomes"].insert(1, [0, 12, 6])
        self.assertEqual(advise(d), result)

    def test_three_promises(self):
        q = dict(
            example(),
            plans=["one", "two"],
            sources=[
                dict(id="a", fee=1, outcomes=[[4, 0], [0, 4]]),
                dict(id="b", fee=2, outcomes=[[0, 4]]),
            ],
        )
        self.assertEqual(advise(q)["next"]["id"], "a")
        same = advise(dict(q, promise="value"))
        self.assertEqual(same["decision"], "two")
        self.assertEqual(same["max_sources_with_changed_value"], 2)
        q["sources"] = [dict(id="a", fee=1, outcomes=[[3, 3], [0, 4]])]
        self.assertEqual(advise(q)["decision"], "two")
        self.assertEqual(advise(dict(q, promise="plan"))["next"]["id"], "a")

    def test_pivot_and_lexicographic_tie(self):
        self.assertEqual(pivotal([0, 0, 0, 1], 2), {0: 2, 1: 1})
        r = compare([[[4, 0], [0, 4]], [[0, 4]]], 1)
        self.assertEqual(r["regret"], 0)
        self.assertFalse(r["stable"])
        self.assertEqual(best([1, 1]), 0)

    def test_evidence(self):
        q = example()
        x = observation(q, [0, 12, 6])
        expired = advise(dict(q, history=[observation(q)]))
        self.assertEqual(expired["reason"], "unavailable_evidence")
        self.assertEqual(expired["spent"], 1)
        for bad in (
            dict(q, current=False),
            dict(q, reviewed=False),
            dict(q, history=[x, x]),
            dict(q, history=[dict(x, fee=2)]),
            dict(q, history=[dict(x, values=[0, 13, 6])]),
            dict(q, history=[x], scope="other"),
            dict(q, history=[x], promise="plan"),
        ):
            out = advise(bad)
            self.assertFalse(out["authority"])
            self.assertIsNone(out["decision"])
            self.assertIsNone(out["next"])
            self.assertEqual(out["mode"], "review")

    def test_validation(self):
        q = example()
        for bad in (
            dict(q, budget=True),
            dict(q, current=1),
            dict(q, promise="skip"),
            dict(q, plans=["dup", "dup", "other"]),
            dict(q, unexpected=1),
            dict(q, history=[{}]),
            dict(q, sources=q["sources"] * 2),
            dict(q, scope="../not-a-file"),
        ):
            with self.assertRaises(ValueError):
                advise(bad)
        q["sources"][0]["outcomes"][1][0] = True
        with self.assertRaises(ValueError):
            advise(q)
