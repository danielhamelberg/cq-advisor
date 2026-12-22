"""Regression cases and an independent exact enumeration of small decision trees."""

from decimal import Decimal
from fractions import Fraction
from random import Random
import unittest

from .acceptance import compare
from .design import synthesize
from .plan import advise, best, money, policy, rank
from .reach import inspect
from .session import replay


def binary():
    return dict(
        objective="select a repair",
        metric="correctness less cost",
        target="identify the fault",
        budget=0.5,
        prior={"a": 0.5, "b": 0.5},
        decisions={"A": {"a": 1, "b": 0}, "B": {"a": 0, "b": 1}},
        probes={"test": dict(cost=0.1, predictions={"a": "x", "b": "y"})},
    )


def parity():
    worlds = ("00", "01", "10", "11")
    return dict(
        binary(),
        prior=dict.fromkeys(worlds, 0.25),
        decisions={
            key: {w: int(w.count("1") % 2 == i) for w in worlds}
            for i, key in enumerate(("even", "odd"))
        },
        probes={
            key: dict(cost=0.1, predictions={w: w[i] for w in worlds})
            for i, key in enumerate(("left", "right"))
        },
    )


def archive(count, probe="left"):
    return [
        dict(probe=probe, value="old", source=str(i), state="expired")
        for i in range(count)
    ]


def enumerate_plans(case, agreement, depth, overhead):
    """Enumerate all informative policies, with no pruning or cached states."""
    def q(number):
        return Fraction(str(number))

    prior = {w: q(p) for w, p in case["prior"].items()}
    utility = [
        {w: q(u) for w, u in row.items()} for row in case["decisions"].values()
    ]
    maximum = {w: max(row[w] for row in utility) for w in prior}

    def visit(worlds, available, funds, left):
        mass = sum(prior[w] for w in worlds)
        stop = max(
            (sum(row[w] * prior[w] for w in worlds) / mass for row in utility
             if not agreement or all(row[w] == maximum[w] for w in worlds)),
            default=Fraction(0),
        )
        choices = {}
        if left:
            for name in available:
                test = case["probes"][name]
                price = q(test["cost"]) + q(overhead)
                predictions = test["predictions"]
                answers = {predictions[w] for w in worlds}
                if price > funds or len(answers) == 1 or not test.get("eligible", True):
                    continue
                value = -price - q(test.get("risk", 0))
                for answer in answers:
                    child = [w for w in worlds if predictions[w] == answer]
                    probability = sum(prior[w] for w in child) / mass
                    future, _ = visit(child, available - {name}, funds - price, left - 1)
                    value += probability * future
                choices[name] = value - stop
        return stop + max([Fraction(0), *choices.values()]), choices

    return visit(list(prior), set(case["probes"]), q(case["budget"]), depth)


class PlanTests(unittest.TestCase):
    def test_exact_budget_and_overrun(self):
        case = dict(binary(), budget=0.1)
        self.assertEqual(advise(case)["probe"], "test")
        for shortlist in (False, True):
            self.assertIsNone(advise(case, overhead=1e-40, shortlist=shortlist)["probe"])
        self.assertEqual(inspect(case, overhead=1e-40)["unreachable_classes"], ["A", "B"])
        reading = dict(probe="test", value="x", source="receipt")
        out = advise(case, [reading], overhead=1e-40)
        self.assertIn("budget overrun", out["issues"])
        self.assertEqual(out["mode"], "review")
        self.assertIsNone(out["decision"])

    def test_strictly_positive_and_tied_margins(self):
        case = binary()
        for shortlist in (False, True):
            case["probes"]["test"]["cost"] = 0.49999999999
            out = advise(case, shortlist=shortlist)
            self.assertEqual(out["probe"], "test")
            self.assertEqual(out["ranking"][0]["net"], 1e-11)
            case["probes"]["test"]["cost"] = 0.5
            out = advise(case, shortlist=shortlist)
            self.assertIsNone(out["probe"])
            self.assertEqual(out["ranking"][0]["net"], 0)

    def test_net_precedes_tie_breakers(self):
        case = binary()
        case["probes"]["other"] = dict(case["probes"]["test"], cost=0.10000000000001)
        case["probes"]["test"]["reversibility"] = 0
        for shortlist in (False, True):
            self.assertEqual(advise(case, shortlist=shortlist)["probe"], "test")
        case["probes"]["other"]["cost"] = 0.1
        self.assertEqual(advise(case)["probe"], "other")
        self.assertEqual(policy(case, []), "other")
        self.assertEqual(best(case, ["a", "b"]), (0.5, "A"))
        self.assertEqual(best(case, ["a", "b"], True), (0.0, None))
        self.assertEqual(money(0.1), Decimal("0.1"))
        rows = rank(case, ["a", "b"], money(0.1), set(case["probes"]), 0, 1, False)
        self.assertEqual(rows, advise(case)["ranking"])

    def test_last_slot_cannot_finance_a_two_step_plan(self):
        case = parity()
        for count, mode in ((126, "experiment"), (127, "unresolved"), (128, "unresolved")):
            events = archive(count)
            for out in (
                advise(case, events),
                advise(case, events, objective_mode="agreement"),
                compare(case, observations=events, threshold=1),
            ):
                self.assertEqual(out["mode"], mode)
                self.assertEqual(out["receipt_slots"], 128 - count)
                self.assertEqual(out["effective_horizon"], 128 - count)
                if count == 128:
                    self.assertEqual(out["reason"], "history_full")
                    self.assertEqual(out["ranking"], [])
            diagnostic = inspect(case, events)
            self.assertEqual(diagnostic["effective_horizon"], 128 - count)
            self.assertEqual(
                diagnostic["unreachable_classes"], [] if count == 126 else ["even", "odd"]
            )

    def test_full_history_still_allows_evidence_and_decisions(self):
        case = binary()
        events = archive(127, "test")
        events.append(dict(probe="test", value="y", source="fresh"))
        for out in (advise(case, events), compare(case, observations=events, threshold=1)):
            self.assertEqual(out["decision"], "B")
            self.assertEqual(out["spent"], 0.1)
            self.assertEqual(out["receipt_slots"], 0)
        events[-1]["value"] = "impossible"
        self.assertEqual(advise(case, events)["mode"], "review")
        with self.assertRaises(ValueError):
            advise(case, archive(129, "test"))

    def test_replay_respects_costs_and_evidence_status(self):
        case = parity()
        settings = {"overhead": 0.05}
        case_id = replay(case, [], settings=settings)["case_id"]

        def run(*events, **kwargs):
            records = [dict(case_id=case_id, observation=e) for e in events]
            return replay(case, records, settings=settings, **kwargs)

        left = dict(probe="left", value="1", source="first", state="retained")
        right = dict(probe="right", value="1", source="second")
        done = run(left, right)
        self.assertEqual((done["spent"], done["remaining"]), (0.15, 0.35))
        self.assertEqual(done["decision"], "even")
        missing = run(left, dict(right, state="unavailable"))
        self.assertEqual(missing["spent"], 0.15)
        self.assertEqual(missing["survivors"], ["10", "11"])
        self.assertEqual(missing["mode"], "unresolved")
        self.assertEqual(run(*archive(128))["reason"], "history_full")
        self.assertEqual(run(left, dict(right, source=" first "))["mode"], "review")
        self.assertEqual(run(left, dict(right, probe="left", value="0"))["mode"], "review")
        registry = list(case["prior"])
        truth = {key: dict(item["predictions"]) for key, item in case["probes"].items()}
        checked = run(left, right, registry=registry, reference=truth)
        self.assertEqual(checked["coverage"], "bounded")
        truth["left"]["11"] = "0"
        disputed = run(left, right, registry=registry, reference=truth)
        self.assertEqual(disputed["comparison_gaps"], [["forecast", "left", "11"]])
        self.assertEqual(disputed["mode"], "review")
        self.assertIsNone(disputed["decision"])
        changed = run(left, right, registry=["00", "01", "11"])
        self.assertEqual(changed["mode"], "review")
        self.assertIsNone(changed["decision"])
        with self.assertRaises(ValueError):
            replay(case, [dict(case_id=case_id, observation=left)], settings={})

    def test_discover_counts_examples_toward_capacity(self):
        request = dict(
            brief=dict(objective="identify a formula", metric="fit", target="unique"),
            fields=["x", "y"],
            domains=[[1, 2, 3], [1, 2, 3]],
            examples=[dict(input=[1, 1], value=1, source=str(i)) for i in range(127)],
            price=0.01,
            budget=0.1,
        )
        last = synthesize(**request)
        self.assertEqual(last["mode"], "experiment")
        self.assertEqual(last["receipt_slots"], 1)
        self.assertEqual(last["effective_horizon"], 1)
        self.assertTrue(all(row["continuation"] == 0 for row in last["ranking"]))
        request["examples"].append(dict(input=[1, 1], value=1, source="final"))
        full = synthesize(**request)
        self.assertEqual(full["reason"], "history_full")
        self.assertEqual(full["effective_horizon"], 0)
        self.assertIsNone(full["probe"])
        request["examples"][-1].update(input=[2, 3], value=6)
        done = synthesize(**request)
        self.assertEqual(done["mode"], "decide")
        self.assertEqual(done["decision"], "product(x,y)")
        self.assertEqual(done["receipt_slots"], 0)

    def test_enumerated_policies(self):
        rng = Random(2471)
        for i in range(48):
            case = parity()
            worlds = tuple(case["prior"])
            cuts = [0, *sorted(rng.sample(range(1, 32), 3)), 32]
            case["prior"] = {w: (cuts[j + 1] - cuts[j]) / 32 for j, w in enumerate(worlds)}
            case["decisions"] = {
                name: {w: rng.randrange(5) / 4 for w in worlds} for name in "ABC"
            }
            case["probes"] = {
                name: dict(
                    predictions={w: str(rng.randrange(3)) for w in worlds},
                    cost=rng.randint(1, 10) / 100,
                    risk=rng.randrange(5) / 100,
                    eligible=rng.randrange(6) > 0,
                )
                for name in "pqrs"
            }
            case["budget"] = rng.randint(1, 25) / 100
            overhead = rng.randrange(4) / 100
            depth = i % 3 + 1
            for mode in ("expected", "agreement"):
                value, gains = enumerate_plans(case, mode == "agreement", depth, overhead)
                out = advise(case, depth=depth, objective_mode=mode, overhead=overhead)
                best_gain = max([Fraction(0), *gains.values()])
                if best_gain > 0:
                    self.assertEqual(gains[out["probe"]], best_gain)
                else:
                    self.assertIsNone(out["probe"])
                self.assertEqual(out["value_if_stop"], float(value - best_gain))
                for row in out["ranking"]:
                    if row["probe"] in gains:
                        self.assertEqual(row["net"], float(gains[row["probe"]]))
