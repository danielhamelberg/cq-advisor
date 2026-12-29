"""Check noisy probes against hand calculations and an exact deterministic oracle."""

from fractions import Fraction
from itertools import product
from math import prod
import unittest
from unittest.mock import patch

from .acceptance import compare
from .continuity import update
from .plan import advise
from .reach import inspect
from .session import replay
from .test_plan import binary, enumerate_plans


def sample_case():
    case = binary()
    case["probes"]["test"]["predictions"] = {
        "a": {"pass": 0.80, "fail": 0.20},
        "b": {"pass": 0.25, "fail": 0.75},
    }
    return case


def expand(case):
    """Draw all readings up front, making each joint outcome a deterministic world."""
    prior = {}
    decisions = {key: {} for key in case["decisions"]}
    probes = {key: dict(t, predictions={}) for key, t in case["probes"].items()}
    for w, p in case["prior"].items():
        rows = [t["predictions"][w] for t in case["probes"].values()]
        laws = [{r: 1} if isinstance(r, str) else r for r in rows]
        for readings in product(*laws):
            world = (w, *readings)
            prior[world] = Fraction(str(p)) * prod(
                Fraction(str(row[x])) for row, x in zip(laws, readings)
            )
            for key, row in decisions.items():
                row[world] = case["decisions"][key][w]
            for probe, x in zip(probes.values(), readings):
                probe["predictions"][world] = x
    return dict(case, prior=prior, decisions=decisions, probes=probes)


class LikelihoodTests(unittest.TestCase):
    def test_issue_3_forecast_and_observation(self):
        case = sample_case()
        row = advise(case)["ranking"][0]
        # Correct decisions have joint mass 0.40 + 0.375, up from 0.50.
        self.assertEqual(row["gross_gain"], 0.275)
        self.assertEqual(row["net"], 0.175)
        self.assertAlmostEqual(row["information_bits"], 0.23159276936956252)
        for reading, probability, a, choice in (
            ("pass", 0.525, 16 / 21, "A"), ("fail", 0.475, 4 / 19, "B")
        ):
            branch = row["outcomes"][reading]
            self.assertEqual(branch["probability"], probability)
            self.assertEqual(branch["decision_if_stop"], choice)
            out = advise(case, [dict(probe="test", value=reading, source="sample")])
            self.assertEqual(branch["posterior"], out["posterior"])
            self.assertEqual(out["posterior"]["a"], a)
            self.assertEqual(out["best_if_forced"], choice)
            self.assertEqual(out["value_if_stop"], branch["value_if_stop"])
            self.assertEqual(out["max_regret_if_stop"], 1)
            self.assertEqual(out["history"][0]["eliminated"], 0)
            self.assertEqual(out["mode"], "unresolved")
            self.assertIsNone(out["decision"])

    def test_zero_mass_and_mixed_readings(self):
        case = binary()
        case["probes"]["test"]["predictions"]["a"] = {
            "x": 0.2, "y": 0.5, "z": 0.3, "never": 0,
        }
        forecasts = advise(case)["ranking"][0]["outcomes"]
        self.assertEqual(set(forecasts), {"x", "y", "z"})
        self.assertEqual(forecasts["y"]["posterior"], {"a": 1 / 3, "b": 2 / 3})
        for value, mode, choice in (("x", "decide", "A"), ("y", "unresolved", None),
                                    ("never", "review", None), ("unknown", "review", None)):
            event = dict(probe="test", value=value, source="demo")
            out = advise(case, [event])
            self.assertEqual((out["mode"], out["decision"]), (mode, choice))
            self.assertEqual(out["spent"], 0.1)

    def test_random_noise_and_point_masses(self):
        case = sample_case()
        row = case["probes"]["test"]["predictions"]
        row["a"] = dict(row["b"])
        noise = advise(case)["ranking"][0]
        self.assertEqual((noise["information_bits"], noise["gross_gain"], noise["net"]),
                         (0, 0, -0.1))
        row.update(a={"x": 1, "y": 0}, b={"y": 1})
        point = advise(case)["ranking"][0]
        for key in ("information_bits", "gross_gain", "net"):
            self.assertEqual(point[key], advise(binary())["ranking"][0][key])

    def test_receipt_states_and_reference(self):
        case = sample_case()
        event = dict(probe="test", value="pass", source="receipt")
        for state, spent, probability in (("retained", 0, 16 / 21), ("expired", 0, 0.5),
                                          ("unavailable", 0.1, 0.5), ("measured", 0.1, 16 / 21)):
            out = advise(case, [dict(event, state=state)])
            self.assertEqual((out["spent"], out["posterior"]["a"]), (spent, probability))
            self.assertEqual(out["probe"] == "test", state == "expired")
        repeated = advise(case, [event, dict(event, source="different")])
        self.assertEqual((repeated["mode"], repeated["spent"]), ("review", 0.2))
        ref = {"test": dict(case["probes"]["test"]["predictions"])}
        checked = replay(case, [], registry=["a", "b"], reference=ref)
        self.assertEqual(checked["coverage"], "bounded")
        ref["test"]["b"] = {"pass": 0.3, "fail": 0.7}
        disputed = replay(case, [], registry=["a", "b"], reference=ref)
        self.assertEqual(disputed["comparison_gaps"], [["forecast", "test", "b"]])
        self.assertEqual(disputed["mode"], "review")

    def test_invalid_distributions_and_search_limits(self):
        case = sample_case()
        row = case["probes"]["test"]["predictions"]
        for bad in (None, [], {}, {" ": 1}, {"x": True}, {"x": "1"}, {"x": float("nan")},
                    {"x": float("inf")}, {"x": -0.1, "y": 1.1}, {"x": 0}, {"x": 0.99},
                    {"x": 1, "y": 1e-40}, {str(i): 1 / 64 for i in range(64)}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                row["a"] = bad
                advise(case)
        with patch("cq_advisor.plan.BRANCH_LIMIT", 3), self.assertRaisesRegex(ValueError, "depth"):
            advise(sample_case())

    def test_deterministic_only_helpers_reject_likelihoods(self):
        case = sample_case()
        with self.assertRaisesRegex(ValueError, "deterministic"):
            compare(case, threshold=0.5)
        with self.assertRaisesRegex(ValueError, "deterministic"):
            inspect(case)
        self.assertIn("deterministic", update(case, [])["reason"])

    def test_shortlist_must_compare_quality_and_cost(self):
        case = sample_case()
        case["probes"]["weak"] = dict(cost=0.01, predictions={
            "a": {"pass": 0.51, "fail": 0.49}, "b": {"pass": 0.49, "fail": 0.51},
        })
        for cost, winner in ((0.1, "test"), (0.275, None)):
            case["probes"]["test"]["cost"] = cost
            for shortlist in (False, True):
                out = advise(case, depth=1, shortlist=shortlist)
                self.assertEqual(out["probe"], winner)

    def test_conditional_continuations(self):
        case = sample_case()
        case["probes"]["test"].update(cost=0.05, risk=0.006)
        case["probes"].update(
            positive=dict(cost=0.07, risk=0.02,
                          predictions={"a": {"yes": 0.6, "?": 0.4}, "b": "?"}),
            negative=dict(cost=0.12, risk=0.01,
                          predictions={"a": "?", "b": {"yes": 0.7, "?": 0.3}}),
        )
        # All three tests with overhead cost exactly 0.27. Risk affects net only.
        for budget, depth, mode in product((0.269, 0.27), (1, 2, 3), ("expected", "agreement")):
            with self.subTest(budget=budget, depth=depth, mode=mode):
                case["budget"] = budget
                _, gains = enumerate_plans(expand(case), mode == "agreement", depth, 0.01)
                out = advise(case, depth=depth, objective_mode=mode, overhead=0.01)
                self.assertEqual(gains[out["probe"]], max(gains.values()))
                self.assertEqual(
                    {r["probe"]: r["net"] for r in out["ranking"]},
                    {key: float(gain) for key, gain in gains.items()},
                )
        events = [
            dict(probe="test", value="pass", source="sample"),
            dict(probe="positive", value="?", source="follow-up"),
        ]
        out = advise(dict(case, budget=0.27), events, overhead=0.01)
        self.assertEqual(out["posterior"], {"a": 32 / 57, "b": 25 / 57})
        self.assertEqual(out["remaining"], 0.13)
        self.assertEqual(out["probe"], "negative")
