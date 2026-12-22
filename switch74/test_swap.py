"""Exercise the advisory interface including scope and evidence failures."""

from copy import deepcopy
from itertools import permutations
import json
from pathlib import Path
from unittest import TestCase
from .advisor import advise, consistent
from .engine import Feasible


def example():
    return json.loads(Path(__file__).with_name("example.json").read_bytes())


def append(q, result):
    q["history"].append(dict(advise(q)["next"], result=result))
    return advise(q)


class Tests(TestCase):
    def test_examples(self):
        q = example()
        a = append(q, "pass")
        self.assertEqual(a["exchanges"], [["a", "b"]])
        self.assertEqual(a["links"][1], dict(id="b", target="X", status="provisional"))
        b = append(q, "pass")
        self.assertEqual((b["mode"], b["spent"], b["unconfirmed"]), ("done", 18, 1))
        self.assertEqual(b["exchanges"], [["a", "b"], ["b", "c"]])
        self.assertEqual(b["links"][2]["status"], "provisional")
        self.assertFalse(b["authority"])
        self.assertTrue(b["advisory_only"])
        self.assertEqual(b["omitted"]["current"], 1)

    def test_no_answer(self):
        q = example()
        a = append(q, "unavailable")
        self.assertEqual((a["mode"], a["next"], a["spent"]), ("review", None, 9))
        self.assertNotIn("links", a)
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"] * 2))

    def test_duplicates(self):
        q = dict(example(), offers=[["a", "Y"], ["a", "Y"], ["a", "Z"], ["c", "Y"]])
        a = append(q, "pass")
        self.assertEqual(a["omitted"], dict(duplicate=1, current=0, conflict=2))
        self.assertEqual(a["spent"], 9)
        b = append(example(), "fail")
        self.assertEqual(b["exchanges"], [])
        self.assertEqual(b["spent"], 9)

    def test_rejected_link_and_contradiction(self):
        q = dict(example(), offers=[["b", "X"], ["a", "Y"], ["c", "X"]])
        append(q, "fail")
        a = append(q, "pass")
        self.assertEqual(a["links"][1]["status"], "rejected")
        self.assertEqual(a["rejected_in_assignment"], 1)
        b = append(q, "fail")
        self.assertEqual((b["mode"], b["reason"]), ("review", "contradictory_evidence"))
        self.assertNotIn("links", b)

    def test_skip_impossible_without_promoting_inferences(self):
        q = dict(
            example(),
            offers=[["a", "Y"], ["a", "Z"], ["b", "X"], ["c", "X"], ["b", "Z"]],
        )
        append(q, "fail")
        a = append(q, "fail")
        self.assertEqual((a["next"]["id"], a["next"]["target"]), ("b", "Z"))
        self.assertEqual(
            (a["spent"], a["remaining"], a["omitted"]["impossible"]), (18, 9, 2)
        )
        self.assertEqual(a["confirmed"], 0)
        b = append(q, "pass")
        self.assertEqual((b["mode"], b["spent"], b["confirmed"]), ("done", 27, 1))
        self.assertEqual(b["links"][0]["status"], "provisional")
        self.assertEqual(b["links"][1]["status"], "confirmed")

    def test_replay_previously_billed_impossible_check(self):
        q = dict(example(), offers=[["a", "Y"], ["a", "Z"], ["b", "X"]])
        append(q, "fail")
        a = append(q, "fail")
        self.assertEqual(
            (a["mode"], a["spent"], a["omitted"]["impossible"]), ("done", 18, 1)
        )
        old = dict(
            contract=a["contract"], previous=a["receipt"], id="b", target="X", fee=9
        )
        for result, reason in (
            ("fail", "exhausted"),
            ("pass", "contradictory_evidence"),
            ("unavailable", "missing_evidence"),
        ):
            log = q["history"] + [dict(old, result=result)]
            b = advise(dict(q, history=log))
            self.assertEqual((b["reason"], b["spent"], b["remaining"]), (reason, 27, 0))
            if result != "fail":
                self.assertEqual(b["mode"], "review")
                self.assertNotIn("links", b)
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"] + [dict(old, result="fail", fee=0)]))

    def test_mixed_history_cannot_resume_old_billing_after_a_skip(self):
        q = dict(
            example(),
            offers=[["a", "Y"], ["a", "Z"], ["b", "X"], ["c", "X"], ["b", "Z"]],
        )
        append(q, "fail")
        current = append(q, "fail")
        # The old rule asks b/X, the new rule asks b/Z. Neither asks c/X.
        mixed = dict(current["next"], id="c", target="X", result="fail")
        with self.assertRaises(ValueError):
            advise(dict(q, history=q["history"] + [mixed]))

    def test_support_against_every_three_row_graph(self):
        rows = range(3)
        pairs = [(i, j) for i in rows for j in rows]
        for frozen in ([], [1], [0, 2]):
            for mask in range(1 << len(pairs)):
                state = Feasible(rows)
                for i in frozen:
                    state.record(i, i, True)
                rejected = {p for n, p in enumerate(pairs) if mask & (1 << n)}
                for i, j in sorted(rejected):
                    state.record(i, j, False)
                worlds = [
                    p
                    for p in permutations(rows)
                    if all(p[i] == i for i in frozen)
                    and not rejected.intersection(enumerate(p))
                ]
                self.assertEqual(state.valid, bool(worlds))
                self.assertEqual(
                    {(i, j) for i, j in pairs if state.supports(i, j)},
                    {pair for p in worlds for pair in enumerate(p)},
                )
                if worlds:
                    self.assertIn(tuple(state.picks), worlds)

    def test_blocked_by_two_rows_together(self):
        # Both rows need one of the first two targets. Neither has a unique option.
        state = Feasible(range(4))
        for i in (0, 1):
            for j in (2, 3):
                state.record(i, j, False)
        self.assertFalse(state.supports(2, 0))
        self.assertTrue(state.supports(2, 3))
        state.record(2, 3, True)
        self.assertTrue(state.supports(3, 2))
        self.assertFalse(state.supports(3, 0))

    def test_feasibility(self):
        x = [0, 1, 2]
        for frozen in ([], [1], [0, 2]):
            open_edges = [(i, j) for i in x for j in x if i not in frozen]
            for mask in range(1 << len(open_edges)):
                rejected = {p for n, p in enumerate(open_edges) if mask & (1 << n)}
                possible = any(
                    all(i == v[i] for i in frozen)
                    and not rejected.intersection(enumerate(v))
                    for v in permutations(x)
                )
                self.assertEqual(consistent(x, frozen, rejected), possible)

    def test_skip(self):
        for k in ("current", "reviewed", "bijective"):
            self.assertEqual(advise(dict(example(), **{k: False}))["mode"], "review")
        self.assertEqual(advise(dict(example(), full_report=True))["mode"], "skip")
        for b in (0, 8):
            a = advise(dict(example(), budget=b))
            self.assertEqual((a["mode"], a["reason"], a["spent"]), ("done", "limit", 0))

    def test_invalid_inputs(self):
        for k, v in (
            ("current", 1),
            ("budget", True),
            ("budget", 36865),
            ("budget", -1),
            ("scope", "../local"),
            ("items", []),
            ("offers", [["a", "missing"]]),
            ("offers", [["a", "X"]] * 4097),
            ("offers", [[[], {}]]),
            ("unknown", 0),
        ):
            with self.assertRaises(ValueError):
                advise(dict(example(), **{k: v}))
        for k, v in (
            ("id", "A"),
            ("target", "X"),
            ("target", "x"),
            ("digest", "1" * 64),
            ("digest", "x" * 64),
        ):
            q = example()
            q["items"][1][k] = v
            with self.assertRaises(ValueError):
                advise(q)

    def test_history_binding(self):
        q = example()
        append(q, "pass")
        append(q, "pass")
        for k, v in (
            ("fee", 9.0),
            ("contract", "x"),
            ("previous", "x"),
            ("id", "c"),
            ("target", "X"),
            ("result", "fail"),
            ("result", True),
        ):
            r = deepcopy(q)
            r["history"][0][k] = v
            with self.assertRaises(ValueError):
                advise(r)
        for k, v in (
            ("scope", "other"),
            ("budget", 0),
            ("offers", q["offers"][::-1]),
            ("items", q["items"][::-1]),
            ("history", q["history"][::-1]),
            ("full_report", True),
        ):
            with self.assertRaises(ValueError):
                advise(dict(q, **{k: v}))
