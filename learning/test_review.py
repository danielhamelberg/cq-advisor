from copy import deepcopy
from unittest import TestCase

from .demo import packet, token, compare
from .review import InvalidEvidence, advise, digest


class ReviewTests(TestCase):
    def setUp(self):
        self.p = packet()

    def update_receipt(self, i=0, **changes):
        row = self.p["reviews"]["records"][i]
        row.update(evidence=digest(self.p["measurements"][i]), **changes)
        self.p["review_pin"] = digest(self.p["reviews"])

    def test_scopes_and_labels(self):
        self.assertEqual(advise(**self.p)["mode"], "consider")
        self.p.pop("simulation")
        with self.assertRaises(InvalidEvidence):
            advise(**self.p)
        p = packet()
        p["reviews"] = {"verified": True}
        p["review_pin"] = digest(p["reviews"])
        with self.assertRaises(InvalidEvidence):
            advise(**p)

    def test_assessor_conflict_and_relabelled_packet(self):
        self.p["plan"]["assessor"] = self.p["plan"]["producer"]
        self.p["plan_pin"] = digest(self.p["plan"])
        with self.assertRaisesRegex(InvalidEvidence, "own work"):
            advise(**self.p)
        p = packet()
        p["reviews"]["assessor"] = p["plan"]["producer"]
        p["review_pin"] = digest(p["reviews"])
        with self.assertRaisesRegex(InvalidEvidence, "review mismatch"):
            advise(**p)

    def test_tamper_and_unknown_fields(self):
        for key in ("candidate", "unit", "context", "control", "candidate_trace", "plan", "extra"):
            p = packet()
            p["measurements"][0][key] = token("tamper")
            with self.assertRaises(InvalidEvidence, msg=key):
                advise(**p)
        self.p["measurements"][0]["quality"] = True
        self.update_receipt()
        with self.assertRaises(InvalidEvidence):
            advise(**self.p)

    def test_even_a_repinned_inconsistent_review_is_rejected(self):
        for changes in ({"outcome": "loss"}, {"delta": -100}, {"delta": 1.0}):
            self.update_receipt(**changes)
            with self.assertRaises(InvalidEvidence):
                advise(**self.p)

    def test_unfiltered_denominator(self):
        full = advise(**self.p)
        self.assertEqual(full["possible_negative_transfer"], [token("mixed")])
        self.assertEqual(len(full["adverse_units"]), 1)
        self.assertEqual(len(full["surprises"]), 5)
        loss = full["adverse_units"][0]
        self.p["request"]["context"] = token("mixed")
        mixed = advise(**self.p)
        self.assertEqual(mixed["predicted_wins"], 4)
        self.assertIn("adverse_or_small_effect", mixed["reasons"])
        self.assertGreater(mixed["contexts"][token("mixed")]["net_sum"], 0)
        self.assertEqual(mixed["trials"], full["trials"])
        for rows in (self.p["measurements"], self.p["reviews"]["records"]):
            rows[:] = [r for r in rows if r["unit"] != loss]
        self.p["review_pin"] = digest(self.p["reviews"])
        with self.assertRaisesRegex(InvalidEvidence, "denominator"):
            advise(**self.p)
        self.p["plan"]["trials"] = [t for t in self.p["plan"]["trials"] if t["unit"] != loss]
        with self.assertRaisesRegex(InvalidEvidence, "plan pin"):
            advise(**self.p)

    def test_duplicated_artifacts_and_replay(self):
        self.p["measurements"][1]["candidate_trace"] = self.p["measurements"][0]["control_trace"]
        self.update_receipt(1)
        with self.assertRaisesRegex(InvalidEvidence, "repeated trace"):
            advise(**self.p)
        p = packet()
        p["measurements"][1] = p["measurements"][0]
        with self.assertRaisesRegex(InvalidEvidence, "repeated measurement"):
            advise(**p)

    def test_request_guards(self):
        for changes, reason in [
                ({"candidate": token("new")}, "identity_changed"),
                ({"control": token("new")}, "identity_changed"),
                ({"rubric": token("new")}, "identity_changed"),
                ({"attempts": 1}, "repeat"),
                ({"unit": self.p["measurements"][0]["unit"]}, "repeat"),
                ({"context": token("new")}, "unseen_context"),
                ({"context": token("surprise")}, "insufficient_predicted_replication"),
                ({"context": token("costly")}, "cost_or_cap_regression"),
                ({"day": 132}, "stale"), ({"remaining": 499}, "insufficient_budget")]:
            p = packet()
            p["request"].update(changes)
            self.assertIn(reason, advise(**p)["reasons"])
        self.p["request"]["day"] = 104
        with self.assertRaises(InvalidEvidence):
            advise(**self.p)

    def test_failures_preserved(self):
        m = self.p["measurements"][0]
        m.update(status="candidate_failed", quality=0)
        self.update_receipt(outcome="candidate_failed", delta=-5990)
        advice = advise(**self.p)
        self.assertEqual(advice["mode"], "abstain")
        self.assertIn(m["unit"], advice["adverse_units"])
        self.assertEqual(advice["contexts"][token("stable")]["invalid_pairs"], 1)

    def test_cost_overrun_despite_gain(self):
        self.p["measurements"][0].update(cost=510, base_cost=520)
        self.update_receipt()
        self.assertIn("cost_or_cap_regression", advise(**self.p)["reasons"])

    def test_rollback_and_purity(self):
        before = deepcopy(self.p)
        result = advise(**self.p, enabled=False)
        self.assertEqual(result["mode"], "abstain")
        self.assertIn("disabled", result["reasons"])
        self.assertEqual(len(result["adverse_units"]), 1)
        self.assertEqual(before, self.p)
        demo = compare()
        self.assertEqual(demo["sums"], {"no_reuse": 0, "always": 50, "selective": 110, "rollback": 0})
        self.assertEqual(min(r["selective"] for r in demo["rows"]), -350)
