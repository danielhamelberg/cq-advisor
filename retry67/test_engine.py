"""Check each possible contingent policy on small inputs, without the planner's ranker."""

from copy import deepcopy
from fractions import Fraction
from itertools import product
from pathlib import Path
import json
import random
import subprocess
import sys
import unittest

from .engine import advise
from .protect import protect


def demo():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def after(d, a, result):
    r = dict(
        scope=d["scope"], action=a, fee=d["fees"][d["options"].index(a)], result=result
    )
    return dict(d, history=d["history"] + [r])


def enumerate_policies(d):
    """Choose one action per signal, score the whole mapping in each world."""
    opt = d["options"]
    fee = dict(zip(opt, d["fees"], strict=True))
    worlds = d["worlds"]
    denominator = sum(w["mass"] for w in worlds)
    best = (0, 0, 0)
    for i, a in enumerate(opt):
        if fee[a] > d["limit"]:
            continue
        msgs = sorted({w["feedback"][i] for w in worlds if w["answer"] != a})
        available = [None] + [
            b
            for b in opt
            if b != a and d["slots"] == 2 and fee[a] + fee[b] <= d["limit"]
        ]
        for table in product(available, repeat=len(msgs)):
            choice = dict(zip(msgs, table, strict=True))
            gain = cost = 0
            for w in worlds:
                y = w["answer"]
                b = None if a == y else choice[w["feedback"][i]]
                gain += w["mass"] * d["reward"] * (y in (a, b))
                cost += w["mass"] * (fee[a] + (0 if b is None else fee[b]))
            best = max(best, (gain - cost, -cost, -i))
    if best[0] == 0:
        return None
    return (
        opt[-best[2]],
        str(Fraction(best[0], denominator)),
        str(Fraction(-best[1], denominator)),
    )


class Tests(unittest.TestCase):
    def test_policy_space(self):
        rng = random.Random(6717)
        for _ in range(400):
            n = rng.randrange(1, 5)
            opt = list("abcd"[:n])
            worlds = []
            for _ in range(rng.randrange(1, 9)):
                y = rng.choice(opt)
                worlds.append(
                    dict(
                        answer=y,
                        mass=rng.randrange(1, 10),
                        feedback=[None if k == y else rng.choice("xyz") for k in opt],
                    )
                )
            d = dict(
                demo(),
                options=opt,
                worlds=worlds,
                fees=[rng.randrange(6) for k in opt],
                reward=rng.randrange(1, 16),
                limit=rng.randrange(9),
                slots=rng.choice([1, 2]),
            )
            out = advise(d)
            oracle = enumerate_policies(d)
            self.assertFalse(out["authority"])
            if oracle is None:
                self.assertEqual(out["status"], "hold")
                continue
            self.assertEqual((out["action"], out["net"], out["expected_fee"]), oracle)
            for msg, branch in out["branches"].items():
                retry = advise(after(d, out["action"], msg))
                self.assertEqual(retry.get("action"), branch["next"])
                self.assertEqual(retry["spent"], out["fee"])

    def test_two_slots(self):
        d = demo()
        self.assertEqual(advise(dict(d, slots=1))["action"], "A")
        self.assertEqual(advise(dict(d, limit=1))["net"], "4")
        plan = advise(d)
        self.assertEqual(
            (plan["action"], plan["overall_hit"], plan["net"]), ("B", "1", "83/10")
        )
        self.assertEqual(advise(after(d, "B", "high"))["action"], "C")
        self.assertEqual(advise(after(d, "B", "low"))["action"], "A")
        ok = advise(after(after(d, "B", "high"), "C", "@success"))
        self.assertEqual((ok["spent"], ok["status"]), (2, "stop"))

    def test_ties_and_costs(self):
        d = dict(demo(), reward=2, slots=1)
        self.assertEqual(advise(d)["status"], "hold")
        d.update(fees=[1, 0, 0], reward=5)
        self.assertEqual(advise(d)["action"], "B")
        d["worlds"][2]["mass"] = 3
        self.assertEqual(advise(d)["action"], "B")
        self.assertEqual(advise(dict(demo(), limit=0))["status"], "hold")

    def test_pure_diagnostic(self):
        d = demo()
        d["options"].append("D")
        d["fees"] = [1, 1, 1, 0]
        d["limit"] = 1
        for w in d["worlds"]:
            w["feedback"].append("tag" + w["answer"])
        self.assertEqual(advise(d)["action"], "D")
        self.assertEqual(advise(d)["first_hit"], "0")
        self.assertEqual(advise(d)["net"], "9")
        self.assertEqual(advise(after(d, "D", "@success"))["reason"], "conflict")

    def test_split_alias_and_permutation(self):
        d = demo()
        original = advise(d)
        copy = deepcopy(d["worlds"][0])
        copy["mass"] = 3
        d["worlds"][0]["mass"] = 2
        d["worlds"].append(copy)
        d["worlds"].reverse()
        self.assertEqual(advise(d), original)
        for w in d["worlds"]:
            w["answer"] = "rev" + w["answer"]
            w["feedback"] = [
                None if x is None else x + "2" for x in reversed(w["feedback"])
            ]
        d["options"] = ["rev" + x for x in reversed(d["options"])]
        self.assertEqual(advise(d)["action"], "revB")
        self.assertEqual(advise(after(d, "revB", "high2"))["action"], "revC")

    def test_expiry_withdrawal_and_conflicts(self):
        d = demo()
        expired = after(d, "B", "@expired")
        self.assertEqual(advise(expired)["action"], "A")
        self.assertEqual(advise(dict(expired, limit=1))["status"], "hold")
        for r in [
            dict(expired, scope="new"),
            dict(expired, current=False),
            dict(expired, reviewed=False),
            dict(expired, fees=[1, 0, 1]),
            after(d, "B", "@withdrawn"),
            after(d, "B", "missing"),
            after(expired, "B", "@success"),
            after(after(d, "B", "@success"), "C", "miss"),
            after(after(d, "B", "low"), "C", "@success"),
            after(expired, "A", "@expired"),
        ]:
            out = advise(r)
            self.assertEqual(out["status"], "hold")
            self.assertEqual(out["spent"], len(r["history"]))
            self.assertNotIn("action", out)

    def test_wrong_but_possible_reply(self):
        d = demo()
        # If the true answer is A, an incorrect high report routes to C.
        false = after(d, "B", "high")
        self.assertEqual(advise(false)["action"], "C")
        out = advise(after(false, "C", "miss"))
        self.assertEqual((out["reason"], out["spent"]), ("conflict", 2))

    def test_protect(self):
        d = demo()
        # A miss on A leaves B and C possible. C stays even though B is likelier.
        self.assertEqual(protect(after(d, "A", "miss"), "C")["action"], "C")
        self.assertEqual(protect(after(d, "B", "@expired"), "C")["action"], "C")
        self.assertEqual(protect(after(d, "B", "low"), "C")["action"], "A")
        self.assertEqual(protect(after(d, "B", "high"), "A")["reason"], "refuted")
        self.assertEqual(protect(after(d, "B", "@withdrawn"), "A")["status"], "hold")
        self.assertEqual(protect(d, "B")["status"], "hold")
        self.assertEqual(protect(after(d, "B", "low"), "B")["status"], "hold")
        dear = dict(d, fees=[2, 1, 1], limit=3)
        self.assertEqual(protect(after(dear, "B", "low"), "C")["status"], "hold")
        self.assertEqual(
            protect(after(dict(d, reward=2), "A", "miss"), "C")["status"], "hold"
        )
        req = json.dumps(after(d, "B", "high")).encode()
        out = json.loads(
            subprocess.check_output(
                [sys.executable, "-E", "-s", "-B", "-m", "retry67", "--protect", "A"],
                input=req,
            )
        )
        self.assertEqual((out["action"], out["fee"], out["spent"]), ("C", 1, 1))
        self.assertFalse(out["authority"])

    def test_malformed(self):
        d = demo()
        for bad in [
            dict(d, version=True),
            dict(d, limit=-1),
            dict(d, fees=[True, 0, 1]),
            dict(d, slots=3),
            dict(d, worlds=[]),
            dict(d, options=["A", "A", "B"]),
            dict(d, unexpected="yes"),
            dict(d, reviewed=1),
            dict(d, worlds=[dict(d["worlds"][0], feedback=[None, None, "high"])]),
        ]:
            with self.assertRaises(ValueError):
                advise(bad)
        for raw in [
            b"{}",
            b'{"version":1,' + json.dumps(d).encode()[1:],
            b"x" * 65537,
            b"\xff",
        ]:
            out = json.loads(
                subprocess.check_output(
                    [sys.executable, "-E", "-s", "-B", "-m", "retry67"], input=raw
                )
            )
            self.assertEqual(out["status"], "invalid")
            self.assertTrue(out["retain_external_charges"])
            self.assertFalse(out["authority"])
