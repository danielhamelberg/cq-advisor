"""Tests for discovery and CLI boundary behavior on the portable release."""
import json
import unittest

from .agent import advise_json, demo, details, search
from .catalog import COMMANDS
from .test_cli import cli


class AgentTests(unittest.TestCase):
    def test_examples_are_real(self):
        for name in COMMANDS:
            with self.subTest(command=name):
                spec = details(name, True)
                self.assertTrue(spec["guide_text"].strip())
                self.assertTrue(spec["example_fields"])
                result = advise_json(name, spec["request_json"])
                self.assertIs(result["advisory_only"], True)
                self.assertIs(result.get("authority", False), False)

    def test_search(self):
        for query, goal in (("paper trading", "headroom"), ("debug hypotheses", "plan"),
                            ("business", "portfolio"), ("scientific discovery", "discover")):
            self.assertEqual(search(query)["matches"][0]["command"], goal)
        for key in COMMANDS:
            self.assertEqual(search(key)["matches"][0]["command"], key)
        self.assertEqual(search("zzzz")["matches"], [])
        for bad in (0, True, 16):
            with self.assertRaises(ValueError):
                search("group", bad)

    def test_no_path_or_null_history(self):
        for key in ("../LICENSE", "file:///data", "plan --help"):
            with self.assertRaises(ValueError):
                details(key, True)
        for raw in ('{"case":{}, "case":{}}', '{"observations":null}', '{"value":NaN}',
                    '{"budget":0.1234567890123456789}', '[]'):
            with self.assertRaises(ValueError):
                advise_json("plan", raw)
        with self.assertRaises(ValueError):
            advise_json("plan", details("plan")["request_json"], "x")

    def test_demo(self):
        d = demo()
        self.assertEqual(d, json.loads(cli("--demo")))
        self.assertEqual((d["probe"], d["mode"], d["decision"]), ("trace","decide","restart_worker"))
        self.assertEqual((d["spent"], d["remaining"], d["next_probe"]), (0.03,0.08,None))
        self.assertTrue(d["simulated"])

    def test_commands(self):
        self.assertEqual(json.loads(cli("--describe", "worth")),details("worth"))
        self.assertEqual(json.loads(cli("--guide", "group")),details("group", True))
        self.assertEqual(json.loads(cli("--search","paper","trading")),search("paper trading"))
        self.assertEqual(json.loads(cli("--example","plan")),json.loads(details("plan")["request_json"]))
        for args in (("--demo","x"), ("--describe","../x"), ("--example",), ("--search",)):
            self.assertEqual(json.loads(cli(*args,expected=2))["mode"],"review")
