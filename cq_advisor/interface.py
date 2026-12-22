"""Additional public interface checks, kept separate from frozen research policies."""

import csv
from string import punctuation
from unicodedata import normalize

from .continuation import maintenance as original
from .dialect import suggest
from .plan import require
from .stream import review


def _receipts(history, size, maximum):
    require(
        type(history) in (list, tuple) and len(history) <= size,
        "invalid history length",
    )
    refs = set()
    for row in history:
        require(type(row) is dict, "one object per reading")
        source = row.get("source")
        require(
            type(source) is str and len(source) <= maximum and source.isprintable(),
            "invalid receipt",
        )
        key = normalize("NFC", source.strip().casefold())
        require(key and key not in refs, "distinct receipts required")
        refs.add(key)


def maintenance(case, objective=None, *, observation=None, prior_pin=None):
    if observation is not None:
        _receipts([observation], 1, 256)
    result = original(case, objective, observation=observation, prior_pin=prior_pin)
    # A lexical guess in a clarification response can anchor the decision.
    result.pop("interpretation_hint", None)
    return result


def stream(values, price, inspection, accuracy, prior, hazard, history=()):
    _receipts(history, 9, 200)
    out = review(values, price, inspection, accuracy, prior, hazard, history)
    if out["mode"] != "done":
        extra = out.pop("expected_check_charge")
        cap = out.pop("maximum_check_charge")
        out["job_charges"] = {
            "keep": 1,
            "inspect": 1 + inspection,
            "check": {
                "agree": 1 + price,
                "disagree": 1 + cap,
                "expected": 1 + extra,
            },
        }
        out["charge_basis"] = (
            "Includes one mandatory point per job. Worst remaining charge is an upper bound over any choices, including disagreement on every check."
        )
    return out


def dialect(delimiters, quotes, escapes, limit, history=()):
    _receipts(history, 2, 200)
    out = suggest(delimiters, quotes, escapes, limit, history)
    if out.get("answer") is None:
        return out
    # Public omission control. Hold the four other fields fixed and construct
    # counterexamples to identification within a single expanded mechanism.
    witnesses = []
    calls = 0
    for extra in punctuation:
        if extra in delimiters + quotes + escapes:
            continue
        alternate = dict(out["answer"], escapechar=extra)
        for event in history:
            calls += 1
            if next(csv.reader([event["probe"]], **alternate)) != event["reading"]:
                break
        else:
            witnesses.append(extra)
    out["omission_check"] = dict(
        scope="Unlisted ASCII punctuation as escape only. Other fields fixed. No guarantee of completeness.",
        additional_simulations=calls,
        compatible_escapes=witnesses,
    )
    out["total_simulations"] = calls + out["simulations"]
    if witnesses:
        out["mode"] = "unresolved"
        out["reason"] = (
            "An unlisted escape yields the same readings. Confirm the role lists before using the listed fit."
        )
        out["listed_fit"] = out["answer"]
        out["answer"] = None
    return out
