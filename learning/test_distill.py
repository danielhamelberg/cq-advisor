"""Simulation only. Never read or manufacture external evidence."""

import unittest
from .demo import packet
from .review import digest
from .distill import propose


def artificial():
    p = packet()
    # Synthetic fixture balances batches by placing unit i in batch i mod 3.
    # Retain exactly fifteen units; the entire hypothetical plan precedes the review.
    p.pop("request")
    trials = p["plan"]["trials"] = p["plan"]["trials"][:15]
    for i, trial in enumerate(trials):
        trial["batch"] = digest(["simulated-origin", i % 3])
    pin = p["plan_pin"] = digest(p["plan"])
    reviews = p["reviews"]
    reviews["plan"] = pin
    reviews["records"] = reviews["records"][:15]
    p["measurements"] = p["measurements"][:15]
    for m, r in zip(p["measurements"], reviews["records"]):
        m["plan"] = pin
        r["evidence"] = digest(m)
    p["review_pin"] = digest(reviews)
    data = dict(
        schema="paired-context-v1",
        plan=pin,
        day=100,
        fields=["size class"],
        records=[dict(unit=r["unit"], seen=[i % 4]) for i, r in enumerate(trials)],
    )
    return dict(
        p, features=data, feature_pin=digest(data), day=110, setup=50, enabled=True
    )


class PairedHistory(unittest.TestCase):
    def test_net_cost_counted_once(self):
        p = artificial()
        result = propose(**p)
        self.assertEqual(result["scope"], "simulation")
        self.assertFalse(result["history"]["reuse_authorized"])
        self.assertEqual(
            result["procedure_totals"]["always"]["net"],
            sum(r["delta"] for r in p["reviews"]["records"]),
        )
        self.assertEqual(result["unit_count"], 15)
        # Four predicted ties improved. The mixed group also lost one predicted gain.
        self.assertEqual(result["history"]["unexpected"], 5)

    def test_off_and_stale(self):
        p = artificial()
        del p["enabled"]
        self.assertEqual(propose(**p)["mode"], "inactive")
        p.update(day=151, enabled=True)
        self.assertEqual(propose(**p)["mode"], "review")

    def test_no_self_service(self):
        for key in ("plan_pin", "review_pin", "feature_pin"):
            p = artificial()
            p[key] = digest("other")
            with self.assertRaises(ValueError):
                propose(**p)
        p = artificial()
        p["simulation"] = False
        with self.assertRaises(ValueError):
            propose(**p)

    def test_omission_copy_or_lookahead(self):
        for change in ("remove", "copy", "future", "wrong", "later"):
            p = artificial()
            f = p["features"]
            items = f["records"]
            if change == "remove":
                items.pop()
            elif change == "copy":
                items[2] = items[1]
            elif change == "future":
                f["day"] = 101
            elif change == "wrong":
                items[0]["unit"] = digest("different")
            else:
                items[1]["after"] = 5
            p["feature_pin"] = digest(f)
            with self.assertRaises(ValueError):
                propose(**p)

    def test_cost_and_failed_pair_control(self):
        for mode in ("candidate_failed", "control_failed", "both_failed"):
            p = artificial()
            m = p["measurements"][0]
            m["status"] = mode
            if mode != "control_failed":
                m["quality"] = 0
            if mode != "candidate_failed":
                m["base_quality"] = 0
            r = p["reviews"]["records"][0]
            r.update(
                evidence=digest(m),
                outcome=mode,
                delta=m["quality"] - m["base_quality"] - m["cost"] + m["base_cost"],
            )
            p["review_pin"] = digest(p["reviews"])
            result = propose(**p)
            if mode == "candidate_failed":
                self.assertEqual(result["history"]["candidate_failures"], 1)
                self.assertIn(m["unit"], result["history"]["adverse_units"])
                self.assertEqual(result["unit_count"], 15)
            else:
                self.assertEqual(result["mode"], "review")
                self.assertNotIn("candidate", result)
