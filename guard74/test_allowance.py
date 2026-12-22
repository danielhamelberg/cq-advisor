"""Policy tests use only the portable public API."""

from copy import deepcopy
import json
from pathlib import Path
from unittest import TestCase
from .advisor import advise, CHOICES


def example():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def execute(q, states):
    truth = {
        k["id"]: bool(v & (1 << i))
        for v, group in zip(states, q["groups"], strict=True)
        for i, k in enumerate(group)
    }
    bill = 0
    base = 3 * (8 + q["unit"])
    while True:
        a = advise(q)
        assert (
            a["authority"] is False
            and a["spent"] == bill
            and a["remaining"] == a["limit"] - bill
        )
        if a["mode"] == "done":
            assert set(a["established_pass"]) == {k for k in truth if truth[k]}
            assert set(a["established_fail"]) == {k for k in truth if not truth[k]}
            assert bill <= base * len(states) + q["allowance"]
            return a
        n = a["next"]
        assert (
            bill + a["worst_remaining_in_group"]
            <= a["prefix_limit"]
            == base * a["group"] + q["allowance"]
        )
        assert a["future_individual_reserve"] == base * (len(states) - a["group"])
        assert n["fee"] == 8 + len(n["ids"]) * q["unit"]
        bill += n["fee"]
        assert bill <= a["prefix_limit"]
        ok = all(truth[k] for k in n["ids"])
        q["history"].append(dict(n, result="pass" if ok else "fail"))


class Tests(TestCase):
    def test_standalone_strategy_keeps_its_own_allowance(self):
        from .engine import choose, State
        pairs = ((88, 78), (96, 86), (78, 68))
        self.assertEqual(choose("bank32", pairs, 1, State()), "five")
        self.assertEqual(choose("bank32", pairs, 1, State(), allowance=16), "four")

    def test_select_with_actual_allowance(self):
        # 54 already spent. The third ceiling is 91. A whole-group plan
        # can cost 38, but the pair can cost at most 37.
        for rule in ("recent", "all", "three"):
            q = dict(example(), allowance=10, rule=rule)
            for _ in range(6):
                q["history"].append(dict(advise(q)["next"], result="pass"))
            a = advise(q)
            self.assertEqual(a["procedure"], "pair")
            self.assertEqual(a["next"]["ids"], ["parser3", "report3"])
            self.assertEqual(a["spent"] + a["proposal_worst"], 91)
            self.assertEqual(a["prefix_limit"], 91)
            self.assertEqual(execute(dict(q, history=[]), [7] * 4)["spent"], 84)
            self.assertEqual(execute(dict(q, history=[]), [7, 7, 0, 0])["spent"], 118)
            below = dict(q, history=[], allowance=9)
            self.assertEqual(execute(below, [7] * 4)["spent"], 108)

    def test_all_four_group_outcomes(self):
        q = dict(example(), allowance=10)
        ids = [row["id"] for group in q["groups"] for row in group]
        bills = {}

        def replay(bill, possible):
            a = advise(q)
            self.assertEqual(a["spent"], bill)
            self.assertEqual(a["limit"], 118)
            if a["mode"] == "done":
                self.assertEqual(len(possible), 1)
                truth = possible[0]
                passed = {k for i, k in enumerate(ids) if truth & (1 << i)}
                self.assertEqual(set(a["established_pass"]), passed)
                self.assertEqual(set(a["established_fail"]), set(ids) - passed)
                self.assertLessEqual(bill, 118)
                bills[truth] = bill
                return
            self.assertEqual(a["mode"], "ask")
            ask = a["next"]
            self.assertEqual(ask["fee"], 8 + len(ask["ids"]))
            self.assertLessEqual(
                bill + a["worst_remaining_in_group"], 27 * ask["group"] + 10
            )
            mask = sum(1 << ids.index(k) for k in ask["ids"])
            for bit in (True, False):
                rows = [v for v in possible if ((v & mask) == mask) == bit]
                self.assertTrue(rows)
                q["history"].append(dict(ask, result="pass" if bit else "fail"))
                replay(bill + ask["fee"], rows)
                q["history"].pop()

        replay(0, range(1 << len(ids)))
        self.assertEqual(len(bills), 4096)
        self.assertEqual((min(bills.values()), max(bills.values())), (84, 118))

    def test_reserve_and_four_check_fallback(self):
        for rule, last in (("protect", "four"), ("unlocked", "five")):
            q = dict(example(), unit=0, allowance=8, rule=rule)
            out = execute(q, [7] * 4)
            actual = [x["procedure"] for x in out["completed"][2:]]
            self.assertEqual(actual, ["four", last])

    def test_legacy_replay(self):
        q = dict(example(), allowance=10)
        # Fixed starting contract and final receipt from the original release.
        old = "2e34f65174fca3d72dd0c7d6f881ee76cea76e5ff4079adeb1ef101452bba81d"
        first = advise(q)["next"]
        self.assertNotEqual(first["contract"], old)
        q["history"].append(dict(first, result="pass", previous=old, contract=old))
        for _ in range(11):
            q["history"].append(dict(advise(q)["next"], result="pass"))
        out = advise(q)
        self.assertEqual(out["spent"], 108)
        self.assertEqual(
            out["receipt"],
            "def28179714375d209ff0fee1de8a8d18a007cb379b6a7e1a8e410858b8ac6a5",
        )
        q["history"][0] = dict(first, result="pass")
        with self.assertRaises(ValueError):
            advise(q)

    def test_examples(self):
        out = execute(example(), [7, 7, 0, 0])
        self.assertEqual([x["paid"] for x in out["completed"]], [27, 27, 38, 27])
        self.assertEqual(out["spent"], 119)
        self.assertEqual(out["limit"], 124)
        self.assertEqual(execute(example(), [7] * 4)["spent"], 76)
        self.assertEqual(execute(dict(example(), allowance=0), [7] * 4)["spent"], 108)

    def test_grid(self):
        for name in CHOICES:
            for u in (0, 1, 4, 64):
                for allowance in (0, 8, 16):
                    for case in ([0, 0, 7, 7], [7, 7, 0, 7], [3, 4, 6, 2]):
                        with self.subTest(
                            rule=name, unit=u, allowance=allowance, case=case
                        ):
                            execute(
                                dict(example(), unit=u, allowance=allowance, rule=name),
                                case,
                            )

    def test_no_evidence(self):
        q = example()
        first = advise(q)["next"]
        q["history"] = [dict(first, result="unavailable")]
        out = advise(q)
        self.assertEqual((out["mode"], out["spent"], out["next"]), ("review", 9, None))
        self.assertNotIn("established_fail", out)
        q["history"] *= 2
        with self.assertRaises(ValueError):
            advise(q)

    def test_edited_history(self):
        q = example()
        execute(q, [7, 7, 0, 7])
        for k, v in (
            ("unit", 0),
            ("allowance", 8),
            ("scope", "next"),
            ("rule", "two"),
            ("full_report", True),
            ("groups", q["groups"][::-1]),
        ):
            with self.assertRaises(ValueError):
                advise(dict(q, **{k: v}))
        for k, v in (
            ("fee", True),
            ("group", True),
            ("ids", ["report1"]),
            ("previous", "x"),
            ("contract", "x"),
            ("result", "fail"),
        ):
            t = deepcopy(q)
            t["history"][0][k] = v
            with self.assertRaises(ValueError):
                advise(t)
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"][::-1]))
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"] + q["history"][:1]))

    def test_invalid_inputs(self):
        q = example()
        for k, v in (
            ("scope", "../"),
            ("unit", True),
            ("unit", 65),
            ("groups", []),
            ("allowance", -1),
            ("allowance", 17),
            ("rule", "auto"),
            ("extra", 1),
        ):
            with self.assertRaises(ValueError):
                advise(dict(q, **{k: v}))
        for k, v in (
            ("id", "PARSER1"),
            ("floor", True),
            ("estimate", 100),
            ("estimate", 0),
            ("digest", "1" * 64),
        ):
            t = deepcopy(q)
            t["groups"][2][1][k] = v
            with self.assertRaises(ValueError):
                advise(t)

    def test_review(self):
        self.assertEqual(advise(dict(example(), full_report=True))["mode"], "skip")
        for k in ("current", "reviewed"):
            out = advise(dict(example(), **{k: False}))
            self.assertEqual(out["mode"], "review")
            self.assertIsNone(out["next"])
