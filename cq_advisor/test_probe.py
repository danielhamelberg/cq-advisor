from fractions import Fraction
import unittest
from random import Random
from .probe import advise
from .scalar_probes import make


def task():
    return dict(
        version=1,
        scope="example",
        reviewed=True,
        limit=3,
        explore=False,
        goals=["trim", "length", "title"],
        probes=[
            dict(id="first", forecasts=dict(trim=["x"], length=["x"])),
            dict(id="again", forecasts=dict(trim=["x"], length=["x"])),
            dict(id="other", forecasts=dict(title=["y"])),
        ],
        observations=[],
    )


def add(d, key, found):
    return dict(
        d,
        observations=d["observations"]
        + [dict(contract=advise(d)["contract"], id=key, found=found)],
    )


class TestProbe(unittest.TestCase):
    def test_branch(self):
        a = task()
        self.assertEqual(advise(a)["next_id"], "first")
        empty = add(a, "first", [])
        self.assertEqual(advise(empty)["next_id"], "again")
        self.assertEqual(advise(empty)["score_units"], 2)
        partial = add(a, "first", ["length"])
        self.assertEqual(advise(partial)["next_id"], "other")
        both = add(partial, "other", ["trim", "title"])
        self.assertEqual(advise(both)["reason"], "all_exposed")
        self.assertNotIn("next_id", advise(both))

    def test_review(self):
        x = add(task(), "other", [])
        self.assertEqual(advise(dict(x, limit=1))["mode"], "review")
        self.assertEqual(advise(dict(task(), limit=0))["reason"], "budget_spent")
        for d in (
            dict(x, observations=x["observations"] * 2),
            dict(task(), limit=True),
            dict(task(), probes=x["probes"] * 2),
            add(task(), "other", ["wrong"]),
        ):
            with self.assertRaises(ValueError):
                advise(d)

    def test_inactive(self):
        d = dict(task(), probes=[dict(id="quiet", forecasts={})])
        self.assertEqual(advise(d)["mode"], "inactive")
        self.assertEqual(advise(dict(d, explore=True))["reason"], "explore")

    def test_catalogue(self):
        d = make(["len", "lower", "isalnum", "isdecimal"])
        self.assertEqual(advise(d)["mode"], "review")
        self.assertEqual(advise(dict(d, reviewed=True))["next_id"], "u011f50")

    def test_scores(self):
        rng = Random(6202)
        for _ in range(250):
            d = task()
            d["limit"] = 8
            d["explore"] = True
            d["probes"] = [
                dict(
                    id=str(n),
                    forecasts={
                        k: rng.sample(["x", "y", "z"], rng.randrange(1, 4))
                        for k in d["goals"]
                        if rng.randrange(2)
                    },
                )
                for n in range(8)
            ]
            hist = []
            for j in range(rng.randrange(7)):
                hits = [k for k in d["goals"] if rng.randrange(9) == 0]
                hist.append((d["probes"][j]["forecasts"], hits))
                d = add(d, str(j), hits)
            out = advise(d)
            goals = set(d["goals"]) - set().union(*(set(f) for _, f in hist))
            if not goals:
                self.assertEqual(out["reason"], "all_exposed")
                continue

            def value(p):
                return sum(
                    max(
                        (
                            Fraction(1, 2)
                            ** sum(
                                k not in hits and v in f.get(k, []) for f, hits in hist
                            )
                            for v in p["forecasts"].get(k, [])
                        ),
                        default=0,
                    )
                    for k in goals
                )

            best = max(d["probes"][len(hist) :], key=value)
            self.assertEqual(
                (out["next_id"], Fraction(out["score_units"], out["scale"])),
                (best["id"], value(best)),
            )
