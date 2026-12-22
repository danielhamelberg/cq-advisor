"""Suggest a falsifiable intervention hypothesis from paired development evidence."""

from unicodedata import normalize
from .plan import require
from .upgrade import learn, consider, number, check_features


def identity(name):
    require(
        type(name) is str
        and 0 < len(name) <= 128
        and name.isprintable()
        and name.strip(),
        "nonblank printable reference required",
    )
    return normalize("NFC", name.strip().casefold())


def replay(rows, rule, fee):
    values = [row["delta"] - fee for row in rows if consider(rule, row["seen"])]
    return dict(
        calls=len(values),
        net=sum(values),
        losses=sum(v < 0 for v in values),
        ties=sum(v == 0 for v in values),
    )


def analyze(fields, records, fee, setup, *, scope):
    require(scope in ("simulation", "reviewed history"), "unknown study scope")
    require(
        type(fields) is list
        and 1 <= len(fields) <= 6
        and len(set(map(identity, fields))) == len(fields),
        "one to six distinct pre-decision fields required",
    )
    require(
        number(fee) and fee >= 0 and number(setup) and setup >= 0,
        "state nonnegative fees and discovery cost",
    )
    require(
        type(records) is list and 3 <= len(records) <= 128,
        "three to 128 paired results required",
    )
    sources = {}
    units = set()
    for r in records:
        require(
            type(r) is dict
            and set(r) == {"source", "unit", "seen", "delta"}
            and number(r["delta"]),
            "paired row required",
        )
        unit = identity(r["unit"])
        require(unit not in units, "reused evidence unit")
        units.add(unit)
        check_features(r["seen"])
        require(len(r["seen"]) == len(fields), "inconsistent field count")
        sources.setdefault(identity(r["source"]), []).append(
            dict(seen=r["seen"], delta=r["delta"])
        )
    keys = sorted(sources)
    groups = [sources[k] for k in keys]
    require(
        3 <= len(groups) <= 8
        and len(set(map(len, groups))) == 1
        and len(groups[0]) <= 32,
        "supply three to eight balanced independent sources, up to 32 pairs per source",
    )
    signatures = [
        tuple(sorted((tuple(r["seen"]), r["delta"]) for r in g)) for g in groups
    ]
    same_profiles = len(signatures) - len(set(signatures))
    constant = dict(op="always", width=len(fields))
    methods = ("advisor", "empirical")
    fitted = {m: learn(groups, fee, m) for m in methods}
    rule = fitted["advisor"]["rule"]
    folds = []
    work = [*fitted.values()]
    for idx, group in enumerate(groups):
        row = {"source": keys[idx], "always": replay(group, constant, fee)}
        rest = groups[:idx] + groups[idx + 1 :]
        for m in methods:
            fit = learn(rest, fee, m)
            work.append(fit)
            row[m] = dict(rule=fit["rule"], **replay(group, fit["rule"], fee))
        folds.append(row)
    summaries = {}
    for m in (*methods, "always"):
        totals = {
            k: sum(item[m][k] for item in folds)
            for k in ("net", "calls", "losses", "ties")
        }
        totals["negative_groups"] = sum(item[m]["net"] < 0 for item in folds)
        totals["after_setup"] = totals["net"] - (0 if m == "always" else setup)
        summaries[m] = totals
    winner = summaries["advisor"]
    warnings = []
    if same_profiles:
        warnings.append(
            "Matching source profiles need an independence check. Identical values can also occur in independent sources."
        )
    if winner["losses"]:
        warnings.append(
            "The rule picked loss-making interventions on excluded sources."
        )
    if winner["negative_groups"]:
        warnings.append("At least one excluded source loses overall.")
    if winner["after_setup"] <= max(0, summaries["always"]["after_setup"]):
        warnings.append(
            "Replaying the procedure failed to exceed both constant strategies after setup."
        )
    if winner["after_setup"] <= summaries["empirical"]["after_setup"]:
        warnings.append(
            "The ordinary mean criterion matches or exceeds the proposed search."
        )
    if rule["op"] in ("always", "never"):
        warnings.append("The full fit contains no conditional intervention.")
    comparisons = sum(v["candidate_count"] for v in work)
    if same_profiles:
        mode = "review"
        next_test = (
            "Verify independent origins before interpreting the identical profiles."
        )
    elif rule["op"] in ("always", "never") or winner["after_setup"] <= max(
        0, summaries["always"]["after_setup"]
    ):
        mode = "inactive"
        next_test = "Keep this procedure inactive. Preserve the comparison with the simpler alternatives."
    else:
        mode = "experiment"
        next_test = "Freeze the candidate. On new sources compare both sides of the cutoff with always, never and equal-count random placement. Charge acquisition, assessment and search."
    # Distinguish testing a fixed rule from comparing the two ways of fitting it.
    first = None
    identical = rule == fitted["empirical"]["rule"]
    if mode == "experiment":
        first = "advisor"
        if winner["after_setup"] <= summaries["empirical"]["after_setup"]:
            first = "empirical"
            if fitted[first]["rule"]["op"] in ("always", "never"):
                mode = "inactive"
                first = None
                next_test = (
                    "The simpler search returned a constant. Check that control first."
                )
            else:
                next_test = "Test the ordinary mean rule first. " + next_test
        if identical and first:
            next_test += " Both searches returned the same final rule. Test that rule only once. To compare fitting procedures, refit independently on fresh source panels."
    return dict(
        advisory_only=True,
        mode=mode,
        scope=scope,
        fields=fields,
        unit_count=len(records),
        sources=keys,
        identical_profiles=same_profiles,
        fee=fee,
        setup=setup,
        candidate=rule,
        identical_final_rule=identical,
        test_first=first,
        test_rule=fitted[first]["rule"] if first else None,
        full_fit=fitted,
        excluded_source_replay=folds,
        procedure_totals=summaries,
        never_net=0,
        alerts=warnings,
        next_test=next_test,
        evaluated_rules=comparisons,
        paired_record_reads=sum(v["record_reads"] for v in work),
        feature_reads=sum(v["search_feature_reads"] for v in work),
        limits="Replay refits on the other sources. It measures the fitting procedure only. Keep failures and verify provenance and pre-decision availability externally. Setup is supplied per trained method. No trusted endorsement, execution or permission.",
    )


def rehearse(fields, records, fee, setup, scope):
    require(scope == "simulation", "CLI accepts simulated data only")
    return analyze(fields, records, fee, setup, scope=scope)
