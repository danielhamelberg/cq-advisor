"""Public contract checks, including invalid input through the real process."""

from contextlib import redirect_stdout
from io import BytesIO, StringIO
import json
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

from . import __version__
from .__main__ import dispatch, help_text, main, read_request
from .catalog import COMMANDS, describe


ROOT = Path(__file__).resolve().parents[1]


def cli(*args, raw=b"", expected=0):
    run = subprocess.run(
        [sys.executable, "-B", "-S", "-m", "cq_advisor", *args],
        cwd=ROOT, input=raw, timeout=30, capture_output=True,
    )
    if run.returncode != expected or run.stderr:
        raise AssertionError((args, run.returncode, run.stderr[:500], run.stdout[:500]))
    return run.stdout.decode("utf-8")


class PublicInterfaceTests(unittest.TestCase):
    def reject(self, *args, data):
        out = json.loads(cli(*args, raw=data, expected=2))
        self.assertEqual(out["mode"], "review")
        self.assertIs(out["advisory_only"], True)
        self.assertTrue(out["error"])
        self.assertIsNone(out.get("next"))

    def test_inventory(self):
        manifest = json.loads((ROOT / ".codex-plugin/plugin.json").read_bytes())
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(manifest["interface"]["capabilities"], ["Read"])
        self.assertEqual(cli("--version").strip(), __version__)
        self.assertIn(__version__, cli("--help"))
        self.assertIn("--protect NAME", cli("retry", "--help"))
        index = json.loads(cli("--catalog"))
        self.assertEqual(index["default"], "plan")
        self.assertEqual(index["version"], __version__)
        self.assertEqual(index["commands"], {k: describe(k) for k in COMMANDS})
        for name, row in index["commands"].items():
            with self.subTest(name=name):
                self.assertIn(row["example"], help_text(name))
                self.assertTrue((ROOT / row["guide"]).is_file())
                self.assertTrue((ROOT / row["example"]).is_file())
        self.reject("unlisted", data=b"")
        self.reject("retry", "--protect", data=b"")
        self.reject("frame", "ignored", data=b"")

    def test_installed_discovery_suggests_runnable_commands(self):
        def console(*args):
            output = StringIO()
            with patch.object(sys, "argv", ["cq-advisor", *args]), redirect_stdout(output):
                self.assertEqual(main(), 0)
            return output.getvalue()

        self.assertIn("cq-advisor [COMMAND] < request.json", console("--help"))
        help_output = console("retry", "--help")
        self.assertIn("cq-advisor retry [--protect NAME]", help_output)
        self.assertIn("cq-advisor --example retry", help_output)
        self.assertIn("cq-advisor --guide retry", help_output)
        self.assertNotIn(describe("retry")["example"], help_output)
        self.assertNotIn(describe("retry")["guide"], help_output)

        source = json.loads(cli("--describe", "plan"))
        self.assertEqual(source["usage"], "python -B -m cq_advisor plan")
        self.assertNotIn("example_command", source)
        installed = json.loads(console("--describe", "plan"))
        self.assertEqual(installed, {
            **source, "usage": "cq-advisor plan",
            "example_command": "cq-advisor --example plan",
            "guide_command": "cq-advisor --guide plan",
        })
        self.assertEqual(json.loads(console("--example", "plan")), json.loads(installed["request_json"]))
        self.assertTrue(json.loads(console("--guide", "plan"))["guide_text"].strip())

    def test_planner_alias_and_replay(self):
        raw = (ROOT / "examples/dispatch.json").read_bytes()
        self.assertEqual(cli(raw=raw), cli("plan", raw=raw))
        self.assertEqual(json.loads(cli(raw=raw))["probe"], "trace")
        d = json.loads((ROOT / "examples/replay.json").read_bytes())
        reply = json.loads(cli("replay", raw=json.dumps(d).encode()))
        self.assertEqual(reply["probe"], "trace")
        self.assertEqual(reply["spent"], 0.01)
        d["records"].append(dict(
            case_id=reply["case_id"],
            observation=dict(probe="trace", value="hit", source="receipt/2"),
        ))
        done = json.loads(cli("replay", raw=json.dumps(d).encode()))
        self.assertEqual(done["decision"], "restart_cache")
        self.assertEqual(done["spent"], 0.03)
        d["case"]["budget"] = 1
        self.reject("replay", data=json.dumps(d).encode())

    def test_noisy_plan_and_bound_replay(self):
        raw = (ROOT / "examples/plan_noisy.json").read_bytes()
        request = json.loads(raw)
        out = json.loads(cli("plan", raw=raw))
        self.assertEqual((out["probe"], out["ranking"][0]["net"]), ("sample", 0.175))
        request["observations"].append(dict(probe="sample", value="pass", source="sample/1"))
        done = json.loads(cli("plan", raw=json.dumps(request).encode()))
        replay = dict(case=request["case"], records=[])
        pin = json.loads(cli("replay", raw=json.dumps(replay).encode()))["case_id"]
        replay["records"] = [dict(case_id=pin, observation=e) for e in request["observations"]]
        checked = json.loads(cli("replay", raw=json.dumps(replay).encode()))
        self.assertEqual(checked, dict(done, case_id=pin, comparison_gaps=[]))
        self.assertEqual(done["posterior"]["clean_with_signal"], 16 / 21)
        self.assertEqual((done["mode"], done["spent"]), ("unresolved", 0.11))
        row = request["case"]["probes"]["sample"]["predictions"]
        row["clean_with_signal"] = {"pass": 0.7, "fail": 0.3}
        self.reject("replay", data=json.dumps(replay).encode())
        self.reject("plan", data=raw.replace(b'"pass": 0.80', b'"pass": 0.80, "pass": 0.80'))
        self.reject("plan", data=raw.replace(b'0.80', b'0.800000000000000001'))

    def test_no_trust_from_input(self):
        for command, key, value in (
            ("plan", "coverage", "bounded"), ("plan", "authority", True),
            ("replay", "registry", ["cache"]), ("replay", "reference", {}),
            ("robust", "shortcut", True), ("recognize", "shortcut", False),
        ):
            q = json.loads((ROOT / describe(command)["example"]).read_bytes())
            with self.subTest(command=command, field=key):
                self.reject(command, data=json.dumps(dict(q, **{key: value})).encode())

    def test_null_does_not_clear_paid_evidence(self):
        for name in ("configure", "joint", "signal", "witness", "omitted", "maintenance"):
            q = json.loads((ROOT / describe(name)["example"]).read_bytes())
            field = "observation" if name == "maintenance" else "history"
            with self.subTest(name=name):
                q.pop(field, None)
                self.assertEqual(dispatch(name, q)["mode"], "experiment")
                q[field] = None
                self.reject(name, data=json.dumps(q).encode())
        # A null nested reading still has its documented paid, unavailable meaning.
        q = json.loads((ROOT / "examples/handoff_revised.json").read_bytes())
        q["history"].pop()
        q["history"][1]["value"] = None
        result = json.loads(cli("handoff", raw=json.dumps(q).encode()))
        self.assertEqual((result["mode"], result["spent"]), ("review", 3))

    def test_utf8_single_object_and_numeric_limits(self):
        raw = b'{"request":"choose","simple":true}'
        for invalid in (
            raw.decode().encode("utf-16"), raw + raw, b"[]", b"\xff", b"",
            b'{"request":"ok","simple":true,"metric":{"a":1,"a":2}}',
            b'{"request":"\\udc01","simple":true}',
            *(raw[:-1] + b',"metric":' + token + b"}"
              for token in (b"NaN", b"-Infinity", b"Infinity", b"1e500", b"1e-500")),
        ):
            with self.subTest(raw=invalid):
                self.reject("frame", data=invalid)
        for text in ("Hé Daniel", "検証", "📐"):
            q = dict(request=text, simple=True)
            data = b"\xef\xbb\xbf" + json.dumps(q, ensure_ascii=False).encode()
            self.assertEqual(json.loads(cli("frame", raw=data))["request"], text)
            self.assertEqual(read_request(BytesIO(json.dumps(q).encode()), 256), q)

    def test_precision_cannot_change_affordability(self):
        raw = (ROOT / "examples/dispatch.json").read_bytes()
        # After the 0.01 heartbeat, a 0.02 trace is just out of reach.
        low = raw.replace(b'"budget": 0.11', b'"budget": 0.02999999999999999999')
        self.reject("plan", data=low)
        ok = raw.replace(b'"budget": 0.11', b'"budget": 0.0300')
        self.assertEqual(json.loads(cli("plan", raw=ok))["probe"], "trace")

    def test_command_byte_limits(self):
        groups = {
            65_536: {"match", "group", "retry"},
            262_144: {"worth", "batches", "decide"},
        }
        for name, spec in COMMANDS.items():
            limit = next((k for k, names in groups.items() if name in names), 2_000_000)
            self.assertEqual(spec.limit, limit)
        for command in ("group", "decide", "plan"):
            raw = (ROOT / describe(command)["example"]).read_bytes()
            raw = raw.ljust(COMMANDS[command].limit, b" ")
            self.assertTrue(json.loads(cli(command, raw=raw))["advisory_only"])
            self.reject(command, data=raw + b" ")

    def test_retry_protection(self):
        q = json.loads((ROOT / describe("retry")["example"]).read_bytes())
        q["history"] = [dict(scope=q["scope"], action="B", fee=1, result="high")]
        out = json.loads(cli("retry", "--protect", "A", raw=json.dumps(q).encode()))
        self.assertTrue(out["advisory_only"])
        self.assertFalse(out["authority"])
        self.assertEqual((out["action"], out["spent"], out["fee"]), ("C", 1, 1))
