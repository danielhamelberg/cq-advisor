from functools import lru_cache
from itertools import product
from pathlib import Path
import unittest
import json
from random import Random
from .collision import advise


def example():
    root = Path(__file__).parent
    return json.loads(
        (
            root / "witness.json"
            if __package__ == "addon61"
            else root.parent / "examples/collision.json"
        ).read_bytes()
    )


def observe(d, key, label):
    result = advise(d)
    return dict(
        d,
        observations=d["observations"]
        + [dict(id=key, contract=result["contract"], output=label)],
    )


def oracle(rows):
    # Worst possible outlay along the all-pass branch. If it becomes impossible, stop.
    views = sorted({r["input"] for r in rows})
    worlds = list(product("abcx", repeat=len(views)))
    failures = [
        sum(
            1 << i
            for i, r in enumerate(rows)
            if w[views.index(r["input"])] != r["expected"]
        )
        for w in worlds
    ]

    @lru_cache(None)
    def solve(mask):
        if all(b & mask for b in failures):
            return 0
        return min(
            (
                r["cost"] + solve(mask | 1 << i)
                for i, r in enumerate(rows)
                if not mask >> i & 1
            ),
            default=float("inf"),
        )

    return min(b.bit_count() for b in failures), solve(0)


class TestWitness(unittest.TestCase):
    def test_branch(self):
        d = example()
        a = advise(d)
        self.assertEqual(
            (a["next_id"], a["required"], a["minimum_wrong"]), ("gross", 5, 1)
        )
        passed = observe(d, "gross", "120")
        b = advise(passed)
        self.assertEqual((b["next_id"], b["required"], b["spent"]), ("net", 3, 2))
        for other in ("100", "99"):
            stop = advise(observe(d, "gross", other))
            self.assertEqual(stop["mode"], "stop")
            self.assertNotIn("next_id", stop)
        self.assertEqual(advise(observe(passed, "net", "120"))["mode"], "stop")
        self.assertEqual(
            advise(observe(passed, "net", "100"))["reason"], "inconsistent_outputs"
        )

    def test_inactive(self):
        d = example()
        self.assertEqual(advise(dict(d, budget=4))["reason"], "insufficient_budget")
        self.assertEqual(
            advise(dict(d, rows=d["rows"][:1]))["reason"], "no_implied_failure"
        )
        for flag in ("reviewed", "deterministic"):
            self.assertEqual(advise(dict(d, **{flag: False}))["mode"], "review")

    def test_integrity(self):
        d = observe(example(), "gross", "120")
        for field, v in (("budget", 9), ("scope", "updated")):
            self.assertEqual(
                advise(dict(d, **{field: v}))["reason"], "contract_changed"
            )
        with self.assertRaises(ValueError):
            advise(dict(d, observations=d["observations"] * 2))
        with self.assertRaises(ValueError):
            advise(dict(d, rows=d["rows"] * 2))
        with self.assertRaises(ValueError):
            advise(dict(d, authority=True))
        with self.assertRaises(ValueError):
            advise(dict(d, budget=True))
        self.assertEqual(
            advise(observe(dict(example(), budget=1), "gross", "120"))["reason"],
            "over_budget",
        )

    def test_wrong_projection(self):
        d = example()
        # If the port sees an extra unseen flag, both outputs can be correct.
        d["rows"][0]["input"] = "invoice.7.gross"
        self.assertEqual(advise(d)["minimum_wrong"], 0)

    def test_new_cheaper_witness(self):
        d = example()
        d["rows"] += [dict(d["rows"][1], cost=1, id="alias")]
        a = advise(d)
        self.assertEqual(
            (a["required"], a["next_id"], a["minimum_wrong"]), (3, "alias", 1)
        )
        self.assertEqual(advise(observe(d, "gross", "120"))["minimum_wrong"], 2)

    def test_exhaustive(self):
        rng = Random(61714)
        for _ in range(300):
            rows = [
                dict(
                    id=str(i),
                    input=rng.choice("012"),
                    expected=rng.choice("abc"),
                    cost=rng.randint(1, 9),
                )
                for i in range(rng.randint(1, 8))
            ]
            d = dict(example(), budget=100, rows=rows)
            a = advise(d)
            minimum, price = oracle(rows)
            self.assertEqual(minimum, a["minimum_wrong"])
            if minimum:
                self.assertEqual(a["required"], price)
                n = a["next_id"]
                z = advise(observe(d, n, rows[int(n)]["expected"]))
                self.assertNotEqual(n, z["next_id"])
                self.assertEqual(z["price"] + a["price"], price)
            else:
                self.assertEqual(a["mode"], "inactive")
