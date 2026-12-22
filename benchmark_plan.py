"""Optional synthetic timing comparison, independent of the verification suite.

Run this script from the extracted root. For a baseline, copy this file alone
to an extracted 0.30.0 root and run it there with the same Python executable.
"""

import json
from random import Random
from statistics import median
import sys
from time import perf_counter

from cq_advisor import advise


def fixture(labels):
    rng = Random(5600 + labels)
    worlds = [str(i) for i in range(64)]
    return dict(
        objective="isolate",
        metric="utility",
        target="support",
        budget=0.1,
        prior=dict.fromkeys(worlds, 1 / 64),
        decisions={k: {w: int(w == k) for w in worlds} for k in worlds},
        probes={
            k: dict(cost=0.01, predictions={w: str(rng.randrange(labels)) for w in worlds})
            for k in worlds
        },
    )


def measure(labels, repeats=3):
    case = fixture(labels)
    runs = []
    outcomes = set()
    for _ in range(repeats):
        start = perf_counter()
        result = advise(case, depth=2, objective_mode="agreement")
        runs.append(perf_counter() - start)
        outcomes.add((result["mode"], result["probe"]))
    if len(outcomes) != 1:
        raise ValueError("the result changed between repetitions")
    mode, probe = outcomes.pop()
    return dict(labels=labels, mode=mode, probe=probe, median_seconds=median(runs), seconds=runs)


if __name__ == "__main__":
    print(json.dumps(dict(python=sys.version.split()[0], runs=[measure(n) for n in (2, 24, 64)]),
                     indent=2))
