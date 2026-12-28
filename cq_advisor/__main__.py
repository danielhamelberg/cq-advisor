"""One offline UTF-8 request on stdin. The request never chooses an import or file."""

from decimal import Decimal
from importlib import import_module
import json
from math import isfinite
import sys

from . import __version__
from .catalog import COMMANDS, describe

MODULE_PROGRAM = "python -B -m cq_advisor"


def unique(pairs):
    out = dict(pairs)
    if len(out) != len(pairs):
        raise ValueError("duplicate key")
    return out


def _invalid_constant(_):
    raise ValueError("expected finite JSON numbers")


def _number(token):
    value = float(token)
    if not isfinite(value):
        raise ValueError("number outside the supported range")
    if value == 0 and any(c in "123456789" for c in token.lower().split("e")[0]):
        raise ValueError("number too small to represent")
    return value


def _roundtrip_number(token):
    value = _number(token)
    if Decimal(token) != Decimal(str(value)):
        raise ValueError("precision would change a number. Use supported decimals or integer units")
    return value


# These engines use numeric boundaries for purchases or evidence. Refuse
# decimals that would silently move a boundary before the engine sees it.
CHECK_PRECISION = {"plan", "replay", "acceptance", "reach", "discover", "clarify", "measure"}


def _check_unicode(value):
    # JSON escapes can encode an unpaired surrogate even in valid UTF-8 bytes.
    if isinstance(value, str):
        value.encode("utf-8")
    elif isinstance(value, list):
        for item in value:
            _check_unicode(item)
    elif isinstance(value, dict):
        for key, item in value.items():
            _check_unicode(key)
            _check_unicode(item)


def read_request(stream, limit, *, exact=False):
    raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError(f"request too large (maximum {limit} bytes)")
    request = json.loads(
        raw.decode("utf-8-sig"), object_pairs_hook=unique,
        parse_float=_roundtrip_number if exact else _number,
        parse_constant=_invalid_constant,
    )
    if type(request) is not dict:
        raise ValueError("expected a request object")
    if b"\\u" in raw:
        _check_unicode(request)
    return request


# Omission is intentional. A null receipt or ledger cannot safely reset spending.
# Nulls *inside* records keep their command-specific meaning, e.g. a lost reading.
NON_NULL = {
    "order": ("hint",), "recover": ("probabilities",), "headroom": ("extra",),
    "amortize": ("cap",), "ledger": ("cap",), "migrate": ("tests", "reading"),
    "remap": ("tests",), "place": ("reviews",), "pool": ("observation",),
    "maintenance": ("observation",), "replay": ("settings",),
}


def dispatch(name, request, extra=()):
    spec = COMMANDS[name]
    for key in ("history", "observations", *NON_NULL.get(name, ())):
        if key in request and request[key] is None:
            if key in {"history", "observations", "reading", "observation", "reviews"}:
                raise ValueError(
                    f"{key} cannot be null. Reconcile any earlier charges "
                    "and supply the complete record."
                )
            raise ValueError(f"supply {key} or omit it deliberately")
    if extra:
        if name != "retry" or len(extra) != 2 or extra[0] != "--protect":
            raise ValueError("unexpected arguments (retry supports --protect NAME)")
        from retry67.protect import protect

        return protect(request, extra[1])
    if name == "plan":
        allowed = {"case", "observations", "overhead", "depth", "coverage", "objective_mode", "shortlist"}
        if "case" not in request or not request.keys() <= allowed:
            raise ValueError("expected case and optional observations, overhead, depth, coverage, objective_mode and shortlist")
        if request.get("coverage") == "bounded":
            raise ValueError("comparison requires an independent reference")
    if name == "replay" and not request.keys() <= {"case", "records", "settings"}:
        raise ValueError("expected case, records and optional settings")
    if name in ("robust", "recognize"):
        if not request.keys() <= {"case", "observations"}:
            raise ValueError("expected case and optional observations")
        request = dict(request, shortcut=name == "recognize")

    module, function = spec.handler.rsplit(".", 1)
    if name == "derive" and "expression" in request:
        function = "diagnose"
    if name == "response" and "strategy" in request:
        function = "progressive"
    handler = getattr(import_module(module, __package__), function)
    return handler(request) if spec.whole_request else handler(**request)


def cli_description(item, name, program):
    if program == MODULE_PROGRAM:
        return item
    return {
        **item,
        "usage": item["usage"].replace(MODULE_PROGRAM, program, 1),
        "example_command": f"{program} --example {name}",
        "guide_command": f"{program} --guide {name}",
    }


def help_text(name=None, *, program=MODULE_PROGRAM):
    if name is None:
        lines = [
            f"CQ Experiment Advisor {__version__} (offline, advisory only)",
            f"{program} [COMMAND] < request.json",
            "The default is plan. Use COMMAND --help for an example and limits.",
            "Use --catalog for the machine-readable index or --version for the release.",
            "Try --demo [debug|science|operations|business|paper], --search WORDS, --describe COMMAND, --guide COMMAND or --example COMMAND.",
            "",
        ]
        lines.extend(f"  {n:12} {COMMANDS[n].purpose}" for n in sorted(COMMANDS))
        return "\n".join(lines)
    item = cli_description(describe(name), name, program)
    return "\n".join([
        item["purpose"], item["usage"],
        f"Pass one UTF-8 JSON object on stdin, at most {item['max_bytes']:,} bytes.",
        f"Example input: {item.get('example_command', item['example'])}",
        f"Guide: {item.get('guide_command', item['guide'])}",
        "Exit 2 means repair the request. Inspect the result even on exit 0.",
    ])


def main(*, program="cq-advisor"):
    args = sys.argv[1:]
    try:
        if args in (["--help"], ["-h"]):
            print(help_text(program=program))
            return 0
        if args == ["--version"]:
            print(__version__)
            return 0
        if args and args[0] in {"--demo", "--search", "--describe", "--guide", "--example"}:
            from .agent import details, search, demo

            if args[0] == "--demo" and len(args) <= 2:
                result = demo(*args[1:])
            elif args[0] == "--search" and len(args) > 1:
                result = search(" ".join(args[1:]))
            elif args[0] in {"--describe", "--guide", "--example"} and len(args) == 2:
                result = details(args[1], include_guide=args[0] == "--guide")
                if args[0] == "--example":
                    print(json.dumps(json.loads(result["request_json"]), ensure_ascii=True))
                    return 0
                result = cli_description(result, args[1], program)
            else:
                raise ValueError("use --help for discovery flags")
            print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
            return 0
        if args == ["--catalog"]:
            index = dict(
                version=__version__, advisory_only=True, default="plan",
                commands={n: describe(n) for n in sorted(COMMANDS)},
            )
            print(json.dumps(index, indent=2))
            return 0
        name = args[0] if args else "plan"
        if name not in COMMANDS:
            raise ValueError("unknown command. Use --help for the available commands")
        if args[1:] in (["--help"], ["-h"]):
            print(help_text(name, program=program))
            return 0
        if len(args) > 1 and not (name == "retry" and len(args) == 3 and args[1] == "--protect"):
            raise ValueError("unexpected arguments. Use COMMAND --help for usage")
        request = read_request(
            sys.stdin.buffer, COMMANDS[name].limit, exact=name in CHECK_PRECISION
        )
        result = dispatch(name, request, args[1:])
        if name == "retry":
            result["advisory_only"] = True
        print(json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2))
    except (ValueError, RecursionError, TypeError, ArithmeticError) as exc:
        print(json.dumps({"advisory_only": True, "mode": "review", "error": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(program=MODULE_PROGRAM))
