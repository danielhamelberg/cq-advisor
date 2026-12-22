"""Try an exact three-source policy for a binary choice before planning."""

from .robust import solve, validate


def recommend(case, observations=()):
    if (
        observations
        or type(observations) not in (tuple, list)
        or type(case) is not dict
        or type(case.get("labels")) is not list
        or not 1 <= len(case["labels"]) <= 8
        or not all(type(k) is str and len(k) <= 40 for k in case["labels"])
        or len(set(case["labels"])) != 2
    ):
        return solve(case, observations)
    validate(case)
    p = case["probes"]
    labels = case["labels"]
    # One representative rival pair provides a lower bound. If its three
    # cheapest distinctions apply to every other rival, it is tight.
    left = labels[0]
    v = next(i for i, k in enumerate(labels) if k != left)
    right = labels[v]
    used = set()
    chosen = []
    for i in sorted(range(len(p)), key=lambda i: p[i]["cost"]):
        source = p[i]["source"]
        row = p[i]["values"]
        if row[0] != row[v] and source not in used:
            used.add(source)
            chosen.append(i)
            if len(chosen) == 3:
                break
    price = sum(p[i]["cost"] for i in chosen)
    possible = case["limit"] >= 3 and len(chosen) == 3 and price <= case["budget"]
    report = dict(
        advisory_only=True,
        spent=0,
        remaining=case["budget"],
        remaining_slots=case["limit"],
        required_faults=[],
        survivors=list(range(len(labels))),
        states_searched=0,
        method="three_sources",
        scope="Only for the supplied hypotheses with at most one unreliable source group. Verify source identities independently.",
    )
    if not possible:
        return dict(
            report,
            mode="unresolved",
            policy={"unresolved": True},
            conditional_coverage=False,
            worst_additional_charge=0,
        )
    for i in chosen:
        row = p[i]["values"]
        if any((row[0] == bit) != (label == left) for label, bit in zip(labels, row)):
            return solve(case, observations)

    def plan(j, a, b):
        if a == 2 or b == 2:
            return {"decision": left if a == 2 else right}
        i = chosen[j]
        bit = p[i]["values"][0]
        return {
            "probe": i,
            bit: plan(j + 1, a + 1, b),
            str(1 - int(bit)): plan(j + 1, a, b + 1),
        }

    return dict(
        report,
        mode="experiment",
        policy=plan(0, 0, 0),
        conditional_coverage=True,
        worst_additional_charge=price,
    )
