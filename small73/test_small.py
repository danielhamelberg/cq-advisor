"""Tests for use inside the patched archive."""

from fractions import Fraction as Q
from itertools import permutations
import unittest
from .plan import select


class Small(unittest.TestCase):
    def test_strict_example(self):
        for order in permutations([(74, 71), (77, 62), (99, 99)]):
            p, f = zip(*[(Q(v, 100), Q(k, 100)) for v, k in order])
            a, s = select(p, f, 5)
            self.assertEqual(
                (s["upper"], s["expected"], s["depth"]), ("229/100", "990349/500000", 5)
            )
            self.assertEqual(a.status([])[0], 7)
            for w in range(8):
                log = []
                while g := a.status(log)[0]:
                    log.append((g, w & g == g))
                self.assertEqual(a.status(log), (0, w, w ^ 7))
                self.assertEqual(len(log), s["parts"][0]["costs"][w])

    def test_tie(self):
        a, b = select([Q(9, 10)] * 2, [Q(1, 2), Q(3, 4)], 3)
        self.assertEqual(b["expected"], "2")
        self.assertEqual(a.status([])[0].bit_count(), 1)
        self.assertEqual(b["depth"], 2)

    def test_old_log(self):
        from batch73.test_group import example
        from batch73.advisor import advise

        q = example()
        old = "776f0910f5dd2e4da25b0f944373f295fcc348ea4801350067b353b0f0abda5e"
        prior = advise(q)["contract"]
        q["history"] = [
            dict(
                contract=old,
                previous=old,
                ids=["parser", "report"],
                fee=1,
                result="pass",
            )
        ]
        from pathlib import Path

        if (Path(__file__).parent / "compile.py").is_file():
            # The development checkout preserves the original 0.29.0 module.
            self.assertEqual(prior, old)
            self.assertEqual(advise(q)["mode"], "done")
        else:
            self.assertNotEqual(prior, old)
            with self.assertRaises(ValueError):
                advise(q)
