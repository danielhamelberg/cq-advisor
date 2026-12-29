"""Reproduce the portable release checks with the Python standard library."""

import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
INVENTORY = "SHA256SUMS"
# The expected public modes are independent of the command registry. A
# missing command, a silently renamed one, or an example that starts returning
# review must all fail this check, even when the process itself succeeded.
EXAMPLES = {
    "experiment": "plan replay acceptance discover clarify configure derive dialect "
                  "fees handoff horizon joint maintenance omission omitted order pool "
                  "quota recognize recover remap robust signal stream witness adapter",
    "ask": "allowance batches group swap worth",
    "check": "collision decide match measure probe",
    "unresolved": "migrate",
    "consider": "consult",
    "wait": "amortize",
    "reframe": "frame",
    "inactive": "headroom rehearse",
    "plan": "ledger",
    "adaptive": "mend",
    "diagnostic": "place reach",
    "propose": "portfolio",
    "clarify": "price",
    "interpret": "route",
    "conditional": "schedule scope",
    "challenge": "stress",
}
SPECIAL = {
    "clauses": {"review_indices": [3]},
    "metrics": {"review_indices": []},
    "repair": {"advice": "Z"},
    "response": {"action": {"probe": [1, 8]}},
    "retry": {"status": "suggest", "action": "B", "net": "83/10"},
}
VARIANTS = [
    ("plan", "examples/plan_noisy.json", "experiment"),
    ("derive", "examples/roles.json", "experiment"),
    ("handoff", "examples/handoff_revised.json", "unresolved"),
    ("order", "examples/order_checked.json", "inactive"),
    ("batches", "vote71/apply.json", "ask"),
    ("worth", "ceiling72/price.json", "skip"),
]


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_files():
    files = {}
    seen = set()
    for line in (ROOT / INVENTORY).read_text(encoding="utf-8").splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ([.a-zA-Z0-9_/-]+)", line)
        check(match, "invalid manifest entry")
        expected, name = match.groups()
        path = ROOT / name
        check(path.resolve().is_relative_to(ROOT) and name == path.relative_to(ROOT).as_posix()
              and ".." not in path.relative_to(ROOT).parts and name.casefold() not in seen,
              f"ambiguous manifest path {name}")
        seen.add(name.casefold())
        check(path.is_file() and not path.is_symlink(), f"missing release file {name}")
        check(hashlib.sha256(path.read_bytes()).hexdigest() == expected, f"changed file {name}")
        files[name] = path

    # Ignore user data and Python caches. Unlisted code could affect discovery.
    for path in ROOT.rglob("*.py"):
        check(path.relative_to(ROOT).as_posix() in files, f"unlisted source {path.name}")
    for required in ("verify.py", "check_package.py", ".codex-plugin/plugin.json",
                     "skills/cq-experiment/SKILL.md", "QUICKSTART.md"):
        check(required in files, f"missing manifest entry {required}")
    return files


def check_content(files):
    from cq_advisor import __version__
    from cq_advisor.__main__ import unique, _invalid_constant

    checks = dict(python=0, json=0, links=0)
    for name, path in files.items():
        if path.suffix == ".py":
            source = path.read_bytes()
            ast.parse(source, filename=name, feature_version=(3, 11))
            compile(source, name, "exec")
            checks["python"] += 1
        elif path.suffix == ".json":
            json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique,
                       parse_constant=_invalid_constant)
            checks["json"] += 1
        elif path.suffix == ".md":
            for ref in re.findall(r"\]\(([^ )]+)\)", path.read_text(encoding="utf-8")):
                if "://" in ref:
                    continue
                filename, _, anchor = ref.partition("#")
                dest = (path.parent / filename).resolve() if filename else path
                check(dest.is_relative_to(ROOT) and dest.relative_to(ROOT).as_posix() in files,
                      f"missing link in {name} to {ref}")
                if anchor:
                    text = dest.read_text(encoding="utf-8")
                    headings = re.findall(r"^#+ (.*)$", text, flags=re.MULTILINE)
                    check(anchor in {h.lower().replace(" ", "-") for h in headings},
                          f"missing heading in {name} for {ref}")
                checks["links"] += 1
    check((ROOT / "QUICKSTART.md").read_text(encoding="utf-8").splitlines()[0]
          == f"# CQ Experiment Advisor {__version__}", "quickstart version mismatch")
    print(f"PASS  {len(files)} SHA-256 digests, {checks['python']} Python sources, "
          f"{checks['json']} JSON files, {checks['links']} local links", flush=True)


def check_cli():
    from cq_advisor.catalog import COMMANDS, describe
    from cq_advisor.test_cli import cli

    outcomes = {name: {"mode": mode} for mode, names in EXAMPLES.items() for name in names.split()}
    outcomes.update(SPECIAL)
    check(outcomes.keys() == COMMANDS.keys(), "command inventory changed")
    runs = [(name, describe(name)["example"], expected) for name, expected in outcomes.items()]
    runs += [(name, path, {"mode": mode}) for name, path, mode in VARIANTS]
    covered = set()
    for name, path, expected in runs:
        result = json.loads(cli(name, raw=(ROOT / path).read_bytes()))
        check(result.get("advisory_only") is True and result.get("authority", False) is False,
              f"{name} lost its advisory boundary")
        check(all(result.get(k) == v for k, v in expected.items()),
              f"{name} changed its example result for {path}")
        covered.add(path)
    check(all(f"examples/{p.name}" in covered for p in (ROOT / "examples").glob("*.json")),
          "example missing from CLI checks")
    print(f"PASS  {len(COMMANDS)} commands, {len(runs)} example runs", flush=True)


def main():
    if sys.version_info < (3, 11):
        raise SystemExit("Python 3.11 or newer is required")
    files = verify_files()
    check_content(files)
    check_cli()
    for args in (["-m", "unittest", "discover"], ["check_package.py"]):
        subprocess.run([sys.executable, "-E", "-B", "-S", *args], cwd=ROOT, check=True)
    from cq_advisor import __version__

    print(f"PASS  CQ Experiment Advisor {__version__} on Python {sys.version.split()[0]}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, AssertionError) as err:
        raise SystemExit(f"FAILED  {err}") from err
