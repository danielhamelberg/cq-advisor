"""Offline agent discovery. Only the static registry can name bundled files."""

from importlib.resources import files
from io import BytesIO
import json
from pathlib import Path
import re
from .catalog import COMMANDS, describe


# Common goal words that are absent from concise command names.
KEYWORDS = {
    "plan": ("debug diagnose troubleshooting next experiment test hypotheses uncertainty cost information gain "
             "noisy probabilistic likelihood likelihoods bayesian posterior"),
    "replay": "receipts evidence history observations verify",
    "frame": "goal objective assumptions constraints stagnation bottleneck",
    "headroom": "profit strategy backtest trading performance improvement upper bound replay",
    "worth": "research cost benefit expected value additional information ceiling",
    "batches": "calibrate model calls vote",
    "group": "batch verification pass fail testing",
    "allowance": "avoid overspend repeat tests spending cap guard verification groups",
    "swap": "mapping assignment match correction bijection",
    "consult": "evidence sources batch estimates sensitivity",
    "omitted": "missing hypotheses incomplete forecasts",
    "discover": "scientific discovery distinguish rule hypotheses",
    "schedule": "operational planning scheduling",
    "portfolio": "business investment priorities projects allocation",
    "metrics": "metric objective proxy",
}


def search(query, limit=5):
    if not isinstance(query, str) or not query.strip() or len(query) > 512:
        raise ValueError("supply a goal or keyword of 1 to 512 characters")
    if type(limit) is not int or not 1 <= limit <= 15:
        raise ValueError("limit must be 1 to 15")

    def tokens(text):
        return set(re.findall(r"[a-z0-9]+", text.lower())) - {
            "a", "an", "the", "of", "for", "and", "or", "is", "to", "under",
            "i", "can", "my", "in", "on", "how", "with", "what", "which",
        }

    goal = tokens(query)
    matches = []
    for name, spec in COMMANDS.items():
        score = 100 * (query.strip().lower() == name) + 5 * (name in goal)
        score += len(goal & tokens(spec.purpose + " " + KEYWORDS.get(name, "")))
        if score:
            matches.append((-score, name))
    return dict(advisory_only=True, matches=[
        {"command": name, "purpose": COMMANDS[name].purpose}
        for _, name in sorted(matches)[:limit]
    ], total=len(matches))


def bundled(path):
    package = files("cq_advisor")
    if path.split("/")[0] in {"examples", "skills"} or "/" not in path:
        root = package.joinpath("_assets")
        if not root.is_dir():  # Unpacked portable release
            root = Path(__file__).resolve().parents[1]
    else:
        module, path = path.split("/", 1)
        root = files(module)
    return root.joinpath(*path.split("/")).read_text(encoding="utf-8")


def details(command, include_guide=False):
    if command not in COMMANDS:
        raise ValueError("unknown command. Search first or use --catalog")
    spec = describe(command)
    example = bundled(spec["example"])
    result = dict(advisory_only=True, command=command, **spec,
                  request_json=example.strip(), example_fields=list(json.loads(example)),
                  input="One UTF-8 JSON object. Preserve receipts and costs on every update.")
    if include_guide:
        result["guide_text"] = bundled(spec["guide"])
    return result


def advise_json(command, request_json, protect=None):
    """Use exactly the CLI reader, including duplicate-key and precision checks."""
    from .__main__ import CHECK_PRECISION, dispatch, read_request

    if command not in COMMANDS:
        raise ValueError("unknown command")
    if not isinstance(request_json, str):
        raise ValueError("request_json must be the original JSON string")
    request = read_request(BytesIO(request_json.encode("utf-8")), COMMANDS[command].limit,
                           exact=command in CHECK_PRECISION)
    args = () if protect is None else ("--protect", protect)
    result = dispatch(command, request, args)
    if command == "retry":
        result["advisory_only"] = True
    if result.get("advisory_only") is not True or result.get("authority", False) is not False:
        raise ValueError("unexpected advisory boundary")
    return result


CASES = {
    "debug": ("plan", None),
    "science": ("plan", "science.json"),
    "operations": ("schedule", None),
    "business": ("portfolio", None),
    "paper": ("headroom", "paper.json"),
}


def demo(topic="debug"):
    if topic not in CASES:
        raise ValueError("choose a demo from " + ", ".join(CASES))
    if topic != "debug":
        name, asset = CASES[topic]
        raw = (files("cq_advisor").joinpath("cases", asset).read_text(encoding="utf-8")
               if asset else details(name)["request_json"])
        return dict(advisory_only=True, simulated=True, command=name,
                    request=json.loads(raw), result=advise_json(name, raw))
    request = details("plan")["request_json"]
    first = advise_json("plan", request)
    case = json.loads(request)
    reading = dict(probe=first["probe"], value="miss", source="synthetic/trace#2")
    case["observations"].append(reading)
    last = advise_json("plan", json.dumps(case))
    return dict(advisory_only=True, simulated=True, objective=first["objective"],
                remaining_before=first["remaining"], probe=first["probe"],
                cost=first["ranking"][0]["cost"], observation=reading,
                mode=last["mode"], decision=last["decision"], spent=last["spent"],
                remaining=last["remaining"], next_probe=last["probe"],
                next_step="Inspect a real input with --describe plan. Verify assumptions before acting.")
