"""Brute-force the calibration guarantee without using the ranking function."""

import json
from itertools import product
from pathlib import Path
import random
import unittest
from .advisor import advise
from .engine import decide, outcomes, schedule
from .calibrate import compile_archive, inspect


def request(file="example"):
    return json.loads(Path(__file__).with_name(file + ".json").read_bytes())


def paired_archive(budget, *batches):
    groups = []
    for i, (ys, fee) in enumerate(batches):
        rows = [
            dict(id=f"r{i}_{j}", votes=list("AAB"), label=y)
            for j, y in enumerate(ys)
        ]
        groups.append(dict(id=str(i), digest=f"{i:064x}", fee=fee, rows=rows))
    return dict(request(), labels=list("AB"), groups=groups, budget=budget)


def received(x, values):
    a = advise(x)
    k = a["next"]
    x["history"].append(
        dict(
            id=k["id"],
            digest=k["digest"],
            fee=k["fee"],
            contract=a["contract"],
            state="received" if values else "unparsed",
            replies=values,
        )
    )
    return x


def winner(rows, replies):
    def score(w):
        correct = lost = possible = 0
        for row, k in zip(rows, replies, strict=True):
            y = row["label"]
            v = row["votes"]
            base = v[1] if v[1] == v[2] else v[0]
            picked = k if k and w and v.count(k) + w >= v.count(base) else base
            correct += int(y == picked)
            lost += int(base == y and picked != y)
            possible += int(w > 0 and (w == 3 or len(set(v)) > 1))
        return correct, -lost, -possible, -w

    return max(range(4), key=score)


class Tests(unittest.TestCase):
    def test_examples(self):
        x = request()
        a = advise(x)
        self.assertEqual(a["next"]["rows"], ["r1", "r2"])
        self.assertFalse(a["authority"])
        z = advise(received(x, ["B", "C"]))
        self.assertEqual((z["mode"], z["weight"], z["spent"]), ("stop", 1, 1))
        self.assertEqual(advise(received(request(), []))["weight"], 0)

    def test_missing_is_paid(self):
        x = request("apply")
        a = advise(x)
        self.assertEqual(
            (a["active"], a["omit"], a["required"]), (["r1"], ["second"], 1)
        )
        z = advise(received(x, []))
        self.assertEqual(z["unparsed"], ["first"])
        self.assertEqual(
            (z["mode"], z["spent"], z["decisions"]["r1"]), ("stop", 1, "A")
        )
        self.assertEqual(
            advise(received(request("apply"), ["B", "B"]))["decisions"],
            dict(r1="B", r2="C", r3="A"),
        )

    def test_budget_and_stale(self):
        for file in ("example", "apply"):
            for update in (dict(current=False), dict(reviewed=False), dict(budget=0)):
                z = advise(dict(request(file), **update))
                self.assertEqual((z["mode"], z["next"]), ("review", None))
        z = advise(dict(request("apply"), weight=0, budget=0))
        self.assertEqual((z["mode"], z["spent"]), ("stop", 0))

    def test_no_affordable_reply_can_establish_a_weight(self):
        x = paired_archive(1, ("A", 1), ("A", 1), ("B", 1), ("B", 1))
        a = advise(x)
        self.assertEqual((a["mode"], a["reason"], a["spent"]), ("review", "budget", 0))
        self.assertEqual(a["budget_excluded"], ["0", "1", "2", "3"])
        self.assertIsNone(a["next"])
        self.assertIsNone(a["weight"])
        # A paid check from an earlier release still counts.
        event = dict(
            id="0",
            digest=x["groups"][0]["digest"],
            fee=1,
            contract=a["contract"],
            state="received",
            replies=["B"],
        )
        b = advise(dict(x, history=[event]))
        self.assertEqual((b["mode"], b["spent"], b["remaining"]), ("review", 1, 0))

    def test_skip_greedy_opening_that_strands_the_budget(self):
        x = paired_archive(4, ("A", 1), ("BBBB", 4), ("AA", 5))
        self.assertEqual(advise(dict(x, budget=10))["next"]["id"], "0")
        a = advise(x)
        self.assertEqual(a["budget_excluded"], ["0"])
        self.assertEqual(a["next"]["rows"], ["r1_0", "r1_1", "r1_2", "r1_3"])
        self.assertEqual(advise(received(x, ["B"] * 4))["weight"], 1)

    def test_budget_exclusions_never_remove_a_winning_path(self):
        rng = random.Random(7142)
        labels = list("ABC")
        excluded_count = 0
        for _ in range(24):
            rows = [
                dict(votes=rng.choices(labels, k=3), label=rng.choice(labels))
                for j in range(4)
            ]
            fees = [rng.randint(1, 4) for _ in rows]
            groups = [
                dict(id=str(i), rows=[row], fee=fees[i]) for i, row in enumerate(rows)
            ]
            compiled = compile_archive(groups, labels)
            worlds = {
                replies: winner(rows, replies)
                for replies in product([None, *labels], repeat=4)
            }
            # Project every completion onto each purchasable subset. A singleton
            # winner on any projection gives a route to a conclusive answer.
            paths = []
            for mask in range(1, 16):
                subset = [i for i in range(4) if mask >> i & 1]
                projected = {}
                for replies, w in worlds.items():
                    key = tuple(replies[i] for i in subset)
                    projected.setdefault(key, set()).add(w)
                if any(len(s) == 1 for s in projected.values()):
                    paths.append((sum(fees[i] for i in subset), set(map(str, subset))))
            for budget in range(1, sum(fees) + 1):
                out = inspect(compiled, {}, budget)
                excluded = set(out.get("budget_excluded", []))
                excluded_count += len(excluded)
                for price, subset in paths:
                    if price <= budget:
                        self.assertTrue(excluded.isdisjoint(subset))
                        if out["weight"] is None:
                            self.assertIsNotNone(out["next_id"])
        self.assertGreater(excluded_count, 0)

    def test_contract(self):
        x = received(request(), ["B", "A"])
        for update in (
            dict(scope="old"),
            dict(groups=x["groups"][::-1]),
            dict(budget=8),
            dict(history=x["history"] * 2),
        ):
            with self.assertRaises(ValueError):
                advise(dict(x, **update))
        for update in (
            dict(replies=["B"]),
            dict(replies=["B", "?"]),
            dict(fee=True),
            dict(state="unparsed"),
            dict(digest="3" * 64),
            dict(contract="stale"),
        ):
            with self.assertRaises(ValueError):
                advise(dict(x, history=[dict(x["history"][0], **update)]))
        x["groups"][0]["rows"].reverse()
        with self.assertRaises(ValueError):
            advise(x)

    def test_strict_input(self):
        for update in (
            dict(weight=True),
            dict(weight=4),
            dict(labels=["A", "A"]),
            dict(budget=0.1),
            dict(extra=1),
            dict(scope="../"),
            dict(current=1),
            dict(groups=[]),
        ):
            with self.assertRaises(ValueError):
                advise(dict(request("apply"), **update))
        for field in ("id", "digest"):
            x = request()
            x["groups"][1][field] = x["groups"][0][field]
            with self.assertRaises(ValueError):
                advise(x)

    def test_ties_and_omissions(self):
        labels = "ABCDEF"
        rows = list(product(labels, repeat=3))
        for w in range(4):
            for packed in (True, False):
                plan = schedule(rows, w, labels, 5, packed)
                idx = [i for b in plan["keep"] for i in plan["full"][b]]
                self.assertEqual(
                    sorted(i for g in plan["full"] for i in g), list(range(len(rows)))
                )
                for i, v in enumerate(rows):
                    legal = outcomes(v, w, labels)
                    base = v[1] if v[1] == v[2] else v[0]
                    self.assertEqual(decide(v, None, w), base)
                    for k in labels:
                        pick = k if w and v.count(k) + w >= v.count(base) else base
                        self.assertEqual(decide(v, k, w), pick)
                        if i not in idx:
                            self.assertEqual(pick, base)
                    self.assertEqual(len(legal) > 1, i in plan["active"])

    def test_all_completions(self):
        rng = random.Random(7141)
        labels = list("ABC")
        for _ in range(45):
            rows = [
                dict(votes=rng.choices(labels, k=3), label=rng.choice(labels))
                for j in range(4)
            ]
            groups = [dict(id=str(j), rows=[v], fee=1) for j, v in enumerate(rows)]
            compiled = compile_archive(groups, labels)
            actual = rng.choices([None, *labels], k=4)
            for mask in range(16):
                got = {str(i): [a] for i, a in enumerate(actual) if mask >> i & 1}
                a = inspect(compiled, got, 4 - len(got))
                completions = product(
                    *[got.get(str(i), [None, *labels]) for i in range(4)]
                )
                all_winners = {winner(rows, z) for z in completions}
                self.assertEqual(
                    a["weight"],
                    next(iter(all_winners)) if len(all_winners) == 1 else None,
                )
                self.assertEqual(a["next_id"] is None, len(all_winners) == 1)
                self.assertTrue(all_winners.issubset(a["undefeated"]))
