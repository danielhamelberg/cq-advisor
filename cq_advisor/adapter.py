"""Offline development comparisons. Never load a model or confer authority."""

import hashlib
import json
import re


_AGE = 30
_METER = ("tokens", "calls", "wall_ms")
_CHARGES = ("inference", "tools", "review", "assistance")
_SETUP = ("discovery", "selection", "adaptation")
_VARIANTS = {"original", "reordered", "paraphrased"}


def digest(record):
    """Canonical identity for a JSON record. A digest does not prove custody."""
    data = json.dumps(record, sort_keys=True, ensure_ascii=True,
                      separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(data.encode("ascii")).hexdigest()


def _check(condition, reason):
    if not condition:
        raise ValueError(reason)


def _fields(obj, names):
    _check(type(obj) is dict and obj.keys() == set(names), "missing_or_unknown_field")


def _identifier(value):
    _check(type(value) is str and re.fullmatch("[a-f0-9]{64}", value),
           "invalid_identifier")
    return value


def _number(value, low=0, high=10**12):
    _check(type(value) is int and low <= value <= high, "invalid_integer")
    return value


def _array(items, low, high):
    _check(type(items) is list and low <= len(items) <= high, "invalid_count")
    return items


def _manifest(plan, pin, now):
    _number(now, high=100000)
    _fields(plan, ("schema", "scope", "producer", "assessor", "day", "controls",
                   "base", "candidates", "groups"))
    _check(plan["schema"] == "adapter-plan-v1" and
           plan["scope"] in ("synthetic-development", "public-development"),
           "development_only")
    _check(_identifier(plan["producer"]) != _identifier(plan["assessor"]),
           "self_assessment")
    _number(plan["day"], high=now)
    controls = plan["controls"]
    _fields(controls, ("model", "data", "tools", "runtime", "rubric", "budget"))
    for k in ("model", "data", "tools", "runtime", "rubric"):
        _identifier(controls[k])
    budget = controls["budget"]
    _fields(budget, (*_METER, "case_units", "campaign_units"))
    for cap in budget.values():
        _number(cap, low=1)
    methods = [_identifier(plan["base"])]
    methods.extend(_identifier(m) for m in _array(plan["candidates"], 1, 8))
    _check(len(set(methods)) == len(methods), "duplicate_method")
    cases = {}
    seen = set()
    variants = None
    for row in _array(plan["groups"], 1, 128):
        _fields(row, ("group", "prompts"))
        group = _identifier(row["group"])
        _check(group not in seen, "duplicate_group")
        seen.add(group)
        prompts = row["prompts"]
        _check(type(prompts) is dict and "original" in prompts and
               prompts.keys() <= _VARIANTS, "unknown_prompt_design")
        if variants is None:
            variants = set(prompts)
        _check(prompts.keys() == variants, "unbalanced_variants")
        for variant, prompt in prompts.items():
            _check(_identifier(prompt) not in seen, "duplicate_prompt")
            seen.add(prompt)
            cases[prompt] = (group, variant)
    _check(digest(plan) == _identifier(pin), "plan_changed")
    return methods, cases, seen


def _read_arm(arm, cases, reserved, controls, dates):
    start, end, now = dates
    control_pin = digest(controls)
    budget = controls["budget"]
    exposures = _array(arm["seen"], 0, 4096)
    prior = {_identifier(x) for x in exposures}
    _check(len(exposures) == len(prior), "duplicate_exposure")
    _check(prior.isdisjoint(reserved["inputs"]), "prior_exposure")
    _fields(arm["setup"], _SETUP)
    setup = {k: _number(arm["setup"][k]) for k in _SETUP}
    totals = {k: 0 for k in (*_METER, *_CHARGES, "quality", "failures")}
    scores = {}
    for run in _array(arm["runs"], len(cases), len(cases)):
        _fields(run, ("trace", "prompt", "controls", "day", "status", "quality",
                      "charges", *_METER))
        trace = _identifier(run["trace"])
        _check(trace not in reserved["traces"], "duplicate_trace")
        reserved["traces"].add(trace)
        prompt = _identifier(run["prompt"])
        _check(prompt in cases and cases[prompt] not in scores, "unmatched_prompt")
        _check(_identifier(run["controls"]) == control_pin, "incomparable_controls")
        day = _number(run["day"], start + 1, end)
        _check(now - day <= _AGE, "stale")
        _check(run["status"] in ("ok", "failed"), "unknown_status")
        quality = _number(run["quality"], high=10000)
        failed = run["status"] == "failed"
        _check(not failed or quality == 0, "failed_run_with_payoff")
        for key in _METER:
            value = _number(run[key])
            _check(value <= budget[key], "resource_cap")
            totals[key] += value
        _fields(run["charges"], _CHARGES)
        for key in _CHARGES:
            totals[key] += _number(run["charges"][key])
        price = sum(run["charges"].values())
        _check(price <= budget["case_units"], "case_cap")
        totals["quality"] += quality
        totals["failures"] += int(failed)
        scores[cases[prompt]] = (quality, quality - price)
    cost = sum(setup.values()) + sum(totals[k] for k in _CHARGES)
    _check(cost <= budget["campaign_units"], "campaign_cap")
    totals.update(setup=setup, cost=cost, net=totals["quality"] - cost)
    return totals, scores


def _paired(reference, treatment):
    base, control = reference
    arm, runs = treatment
    by_group = {}
    by_variant = {}
    for (group, variant), (score, net) in sorted(runs.items()):
        raw0, net0 = control[group, variant]
        delta = score - raw0
        row = by_group.setdefault(group, {})
        row[variant] = dict(quality=delta, marginal=net - net0)
        by_variant[variant] = by_variant.get(variant, 0) + delta
    # Variants of one problem never count as independent replications.
    discordant = []
    adverse = []
    for group, row in by_group.items():
        effects = [item["quality"] for item in row.values()]
        if min(effects) <= 0 < max(effects):
            discordant.append(group)
        if any(item["marginal"] < 0 for item in row.values()):
            adverse.append(group)
    gross = arm["quality"] - base["quality"]
    difference = arm["net"] - base["net"]
    experiment = None
    if arm["failures"] or base["failures"]:
        reason = "failed_pair"
    elif difference <= 0:
        reason = "cost_erased_gain" if gross > 0 else "no_net_gain"
    elif discordant:
        reason = "prompt_sensitive_gain"
        experiment = "counterbalance_prompts"
    elif len(by_variant) == 1:
        reason = "order_untested"
        experiment = "vary_prompt"
    elif adverse or len(by_group) < 2:
        reason = "uneven_or_sparse"
        experiment = "sample_new_groups"
    else:
        reason = "transfer_untested"
        experiment = "repeat_from_clean_start"
    return dict(quality_delta=gross, cost_delta=arm["cost"] - base["cost"],
                net_delta=difference, groups=by_group, variant_quality=by_variant,
                discordant_groups=discordant, adverse_groups=adverse,
                reason=reason, experiment=experiment)


def compare(plan, records, *, now, plan_pin, records_pin):
    """Inspect one complete development ledger. Suggest tests only.

    The calling application is responsible for both expected digests, the clock,
    assessor independence and truthful complete costs. No external operations.
    """
    out = dict(advisory_only=True, development_only=True, mode="abstain")
    try:
        methods, cases, inputs = _manifest(plan, plan_pin, now)
        _fields(records, ("schema", "plan", "assessor", "day", "arms"))
        _check(records["schema"] == "adapter-review-v1" and
               _identifier(records["plan"]) == plan_pin and
               _identifier(records["assessor"]) == plan["assessor"],
               "unmatched_review")
        end = _number(records["day"], plan["day"] + 1, now)
        reserved = {"inputs": inputs, "traces": set()}
        arms = {}
        for arm in _array(records["arms"], len(methods), len(methods)):
            _fields(arm, ("method", "seen", "setup", "runs"))
            key = _identifier(arm["method"])
            _check(key in methods and key not in arms, "unmatched_method")
            arms[key] = _read_arm(arm, cases, reserved, plan["controls"],
                                  (plan["day"], end, now))
        _check(digest(records) == _identifier(records_pin), "records_changed")
    except ValueError as exc:
        return dict(out, reason=str(exc))
    base = arms[plan["base"]]
    paired = {key: _paired(base, arms[key]) for key in sorted(methods[1:])}
    if any(row["experiment"] for row in paired.values()):
        out["mode"] = "experiment"
    return dict(out, scope=plan["scope"], plan=plan_pin, review=records_pin,
                base=plan["base"], totals={k: arms[k][0] for k in sorted(arms)},
                total_units=sum(summary["cost"] for summary, _ in arms.values()),
                comparisons=paired)
