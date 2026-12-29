"""Version-bound replay for the host. A fingerprint detects drift, not authorship."""

import hashlib
import json
from .plan import HISTORY_LIMIT, advise, distribution, label, require, validate


def fingerprint(case, settings):
    raw = json.dumps(
        [case, settings], sort_keys=True, allow_nan=False, separators=(",", ":")
    )
    return hashlib.sha256(raw.encode()).hexdigest()


def replay(case, records, *, settings=None, registry=None, reference=None):
    """Callers source any independent comparison table outside the proposal."""
    validate(case)
    if settings is None:
        settings = {}
    require(
        type(settings) is dict
        and set(settings) <= {"objective_mode", "depth", "overhead", "shortlist"},
        "unexpected replay settings",
    )
    case_id = fingerprint(case, settings)
    require(type(records) is list and len(records) <= HISTORY_LIMIT, "invalid records")
    events = []
    for r in records:
        require(
            type(r) is dict
            and set(r) == {"case_id", "observation"}
            and r["case_id"] == case_id,
            "changed problem or settings, revalidate prior evidence",
        )
        events.append(r["observation"])
    coverage = "unspecified"
    gaps = []
    if registry is not None:
        require(
            type(registry) is list
            and bool(registry)
            and all(map(label, registry))
            and len(registry) == len(set(registry)),
            "invalid comparison registry",
        )
        for w in sorted(set(registry) ^ set(case["prior"])):
            gaps.append(["membership", w])
    if reference is not None:
        require(
            registry is not None
            and type(reference) is dict
            and reference.keys() == case["probes"].keys(),
            "incomplete reference probes",
        )
        for k, row in reference.items():
            require(
                type(row) is dict
                and set(row) == set(registry),
                "incomplete reference forecasts",
            )
            expected = case["probes"][k]["predictions"]
            for w in sorted(row):
                law = distribution(row[w])
                if w in expected and distribution(expected[w]) != law:
                    gaps.append(["forecast", k, w])
        coverage = "bounded"
    if gaps:
        coverage = "challenged"
    result = advise(case, events, coverage=coverage, **settings)
    result.update(case_id=case_id, comparison_gaps=gaps)
    return result
