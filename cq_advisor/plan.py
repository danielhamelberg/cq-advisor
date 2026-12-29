"""Finite-world experimental design. All conclusions condition on the supplied table."""

from math import fsum, isfinite, lcm, log2
from decimal import Decimal
from fractions import Fraction

EPS = 1e-10
HISTORY_LIMIT = 128
BRANCH_LIMIT = 2_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def label(x):
    return type(x) is str and 0 < len(x.strip()) <= 1024


def number(x, lo=0, hi=1):
    return type(x) in (float, int) and lo <= x <= hi and isfinite(x)


def money(x):
    return Decimal(str(x))


def mapping(x, maximum, empty=False):
    return (
        type(x) is dict
        and (empty or bool(x))
        and len(x) <= maximum
        and all(map(label, x))
    )


def distribution(prediction):
    """Canonical probability law for one world, with zero-mass readings removed."""
    if label(prediction):
        return {prediction: 1}
    require(
        mapping(prediction, 64) and all(map(number, prediction.values())),
        "expected a reading or a nonempty distribution of probabilities in [0,1]",
    )
    law = {x: Fraction(str(p)) for x, p in prediction.items() if p}
    require(sum(law.values()) == 1, "reading probabilities must sum to one")
    return law


def channels(probes):
    """Compile only probes that use the distribution form."""
    result = {}
    for key, test in probes.items():
        row = test["predictions"]
        if all(map(label, row.values())):
            continue
        laws, readings = {}, set()
        for world, prediction in row.items():
            laws[world] = distribution(prediction)
            readings.update([prediction] if label(prediction) else prediction)
        require(len(readings) <= 64, "at most 64 reading labels per probe")
        result[key] = laws
    return result


def validate(case, *, deterministic=False):
    require(
        type(case) is dict
        and set(case)
        == {"objective", "metric", "target", "budget", "prior", "decisions", "probes"},
        "expected an objective, metric, target, budget, prior, decisions and probes only",
    )
    for field in ("objective", "metric", "target"):
        require(label(case[field]), "clarify " + field)
    require(number(case["budget"], hi=1000), "invalid budget")
    prior = case["prior"]
    require(
        mapping(prior, 64)
        and all(number(p, EPS) for p in prior.values())
        and abs(fsum(prior.values()) - 1) < EPS,
        "prior must sum to one",
    )
    require(mapping(case["decisions"], 64), "invalid decisions")
    for row in case["decisions"].values():
        require(
            mapping(row, 64)
            and row.keys() == prior.keys()
            and all(map(number, row.values())),
            "expected utility of each decision in each world, in [0,1]",
        )
    require(
        mapping(case["probes"], 64, True) and "stop" not in case["probes"],
        "invalid probes",
    )
    for name, test in case["probes"].items():
        require(
            type(test) is dict
            and {"cost", "predictions"}
            <= set(test)
            <= {"cost", "predictions", "risk", "reversibility", "eligible"},
            "invalid experiment fields",
        )
        require(
            number(test["cost"], EPS, 1000)
            and number(test.get("risk", 0))
            and number(test.get("reversibility", 1))
            and type(test.get("eligible", True)) is bool,
            "invalid cost, expected loss, reversibility or eligibility",
        )
        row = test["predictions"]
        require(
            mapping(row, 64)
            and row.keys() == prior.keys(),
            "incomplete forecasts for " + name,
        )
    laws = channels(case["probes"])
    require(not deterministic or not laws, "this command requires deterministic string predictions")
    return laws


def partition(worlds, test):
    groups = {}
    for w in worlds:
        groups.setdefault(test["predictions"][w], []).append(w)
    return groups


def entropy(probabilities):
    return -fsum(p * log2(p) for p in probabilities if p)


class _Planner:
    """Compare exact probability-weighted payoffs without normalizing at every branch.

    A node's score is its utility times its joint mass. Scale utilities and
    charges to integers, then reserve a common denominator for each future
    reading. Child scores can be added directly. Only presentation and the
    information tie-breaker need floating point.
    """

    def __init__(self, case, overhead=0, laws=None):
        self.probes = case.get("probes", {})
        if laws is None:
            laws = channels(self.probes)
        self.factor = lcm(*(p.denominator for table in laws.values()
                            for law in table.values() for p in law.values()))
        self.likelihoods, self.noise = {}, {}
        for key, table in laws.items():
            self.likelihoods[key], self.noise[key] = {}, {}
            for w, law in table.items():
                self.likelihoods[key][w] = {
                    x: p.numerator * (self.factor // p.denominator) for x, p in law.items()
                }
                self.noise[key][w] = entropy(map(float, law.values()))
        self.work = 0
        inputs = {overhead, case.get("budget", 0), *case["prior"].values()}
        for row in case["decisions"].values():
            inputs.update(row.values())
        for test in self.probes.values():
            inputs.update((test["cost"], test.get("risk", 0)))
        ratios = {x: money(x).as_integer_ratio() for x in inputs}
        self.unit = lcm(*(den for _, den in ratios.values()))
        units = {x: num * (self.unit // den) for x, (num, den) in ratios.items()}
        self.budget = units[case.get("budget", 0)]
        self.overhead = overhead
        self.debit = {
            k: units[t["cost"]] + units[overhead] for k, t in self.probes.items()
        }
        self.loss = {k: units[t.get("risk", 0)] for k, t in self.probes.items()}
        self.weights = {w: units[p] for w, p in case["prior"].items()}
        self.payoff = {
            k: {w: units[u] for w, u in row.items()}
            for k, row in sorted(case["decisions"].items())
        }
        self.ideal = {
            w: max(row[w] for row in self.payoff.values()) for w in self.weights
        }
        self.terminals = {}

    def terminal(self, weights, agreement):
        # Two readings can preserve identical support while reversing the best action.
        group = tuple(weights.items())
        if group not in self.terminals:
            mass = sum(weights.values())
            perfect = sum(m * self.ideal[w] for w, m in group)
            top, choice = -1, None
            for key, row in self.payoff.items():
                score = sum(m * row[w] for w, m in group)
                if score > top:
                    top, choice = score, key
                    if top == perfect:
                        break
            if self.likelihoods and len(self.terminals) >= 8192:
                self.terminals.clear()
            self.terminals[group] = mass, perfect, top, choice
        mass, perfect, top, choice = self.terminals[group]
        # Every prior weight is strictly positive. A single action achieves
        # the perfect score iff it maximizes utility in every remaining world.
        if agreement and top != perfect:
            return mass, perfect, 0, None
        return mass, perfect, top, choice

    def observe(self, weights, key, reading):
        # The common denominator cancels when replaying a single observed branch.
        if key in self.likelihoods:
            table = self.likelihoods[key]
            return {w: m * table[w][reading] for w, m in weights.items() if reading in table[w]}
        row = self.probes[key]["predictions"]
        return {w: m for w, m in weights.items() if row[w] == reading}

    def branches(self, weights, key):
        parts = {}
        if key in self.likelihoods:
            table = self.likelihoods[key]
            for w, mass in weights.items():
                unit = mass // self.factor
                for x, p in table[w].items():
                    parts.setdefault(x, {})[w] = unit * p
        else:
            row = self.probes[key]["predictions"]
            for w, mass in weights.items():
                parts.setdefault(row[w], {})[w] = mass
        if self.likelihoods:
            self.work += sum(map(len, parts.values()))
            require(self.work <= BRANCH_LIMIT, "likelihood search too large. Reduce depth or probes")
        return parts

    def rank(self, weights, remaining, available, depth, agreement, *, nested=False):
        if not nested and self.likelihoods:
            # Reserve one integer denominator per future reading. Each split then
            # conserves mass exactly, even when some branches stop early.
            reserve = self.factor ** depth
            weights = {w: m * reserve for w, m in weights.items()}
        total, perfect, base, _ = self.terminal(weights, agreement)
        scale = total * self.unit
        rows = []
        for key in available:
            t = self.probes[key]
            debit = self.debit[key]
            if not t.get("eligible", True) or debit > remaining:
                continue
            charge = total * (debit + self.loss[key])
            # Even perfect information cannot justify this continuation.
            # Keep all affordable root options for the comparison report.
            if nested and charge >= perfect - base:
                continue
            parts = self.branches(weights, key)
            noisy = key in self.likelihoods
            informative = len(parts) > 1
            if noisy:
                table = self.likelihoods[key]
                first = table[next(iter(weights))]
                informative = any(table[w] != first for w in weights)
            if nested and not informative:
                continue
            forecasts = {}
            gain, continuation = -base, 0
            for reading, group in parts.items():
                mass, limit, value, action = self.terminal(group, agreement)
                gain += value
                forecasts[reading] = dict(
                    probability=mass / total,
                    surviving=list(group),
                    decision_if_stop=action,
                    value_if_stop=value / (mass * self.unit),
                )
                if noisy and not nested:
                    forecasts[reading]["posterior"] = {w: m / mass for w, m in group.items()}
                if depth > 1 and informative and limit > value:
                    extra, follow = self.rank(
                        group,
                        remaining - debit,
                        available - {key},
                        depth - 1,
                        agreement,
                        nested=True,
                    )
                    if extra > 0:
                        continuation += extra
                        forecasts[reading].update(
                            next_probe=follow[0]["probe"],
                            extra_net=extra / (mass * self.unit),
                        )
            bits = entropy(f["probability"] for f in forecasts.values())
            if noisy:
                # I(world; reading) discounts unpredictable but uninformative noise.
                conditional = fsum(m / total * self.noise[key][w] for w, m in weights.items())
                bits = max(0.0, bits - conditional) if informative else 0.0
            net = gain + continuation - charge
            row = dict(
                probe=key,
                gross_gain=gain / scale,
                information_bits=bits,
                cost=t["cost"],
                overhead=self.overhead,
                risk=t.get("risk", 0),
                reversibility=t.get("reversibility", 1),
                continuation=continuation / scale,
                net=net / scale,
                outcomes=forecasts,
            )
            order = (
                -net, row["risk"], -row["reversibility"], row["cost"],
                -round(bits, 12), key,
            )
            rows.append((order, row))
        rows.sort(key=lambda pair: pair[0])
        if not rows:
            return 0, []
        order, _ = rows[0]
        return -order[0], [row for _, row in rows]


def best(case, worlds, require_agreement=False):
    """Return conditional utility and deterministic representative of the argmax."""
    planner = _Planner(case)
    weights = {w: planner.weights[w] for w in worlds}
    mass, _, score, choice = planner.terminal(weights, require_agreement)
    return score / (mass * planner.unit), choice


def rank(case, worlds, remaining, available, overhead, depth, require_agreement):
    """Compatibility entry point for callers ranking an existing state."""
    planner = _Planner(case, overhead)
    num, den = money(remaining).as_integer_ratio()
    _, rows = planner.rank(
        {w: planner.weights[w] for w in worlds}, num * planner.unit // den,
        available, depth, require_agreement
    )
    return rows


def advise(
    case,
    observations=(),
    *,
    overhead=0.0,
    depth=2,
    coverage="unspecified",
    objective_mode="expected",
    shortlist=False,
):
    """Replay observations, preserving unresolved evidence and contradictory readings."""
    laws = validate(case)
    require(type(shortlist) is bool, "invalid shortlist preference")
    require(
        type(depth) is int and depth in (1, 2, 3),
        "choose a horizon of one to three probes",
    )
    require(
        depth < 3 or len(case["probes"]) <= 12,
        "depth three supports at most twelve probes",
    )
    require(objective_mode in ("expected", "agreement"), "invalid objective mode")
    agreement = objective_mode == "agreement"
    require(
        coverage in ("unspecified", "challenged", "bounded"), "invalid coverage state"
    )
    require(number(overhead), "invalid per-probe overhead")
    require(
        type(observations) in (list, tuple) and len(observations) <= HISTORY_LIMIT,
        "invalid history",
    )
    available = set(case["probes"])
    sources, issues, trace = set(), [], []
    planner = _Planner(case, overhead, laws)
    weights = {w: planner.weights[w] for w in sorted(case["prior"])}
    spent = 0
    for event in observations:
        require(
            type(event) is dict
            and {"probe", "value", "source"}
            <= set(event)
            <= {"probe", "value", "source", "state"}
            and all(map(label, event.values()))
            and event.get("state", "measured")
            in ("measured", "expired", "retained", "unavailable"),
            "expected probe, value, source and optional observation state",
        )
        key = event["probe"]
        require(key in case["probes"], "unknown probe")
        t = case["probes"][key]
        state = event.get("state", "measured")
        if state in ("measured", "unavailable"):
            spent += planner.debit[key]
        if event["source"].strip() in sources:
            issues.append("reused evidence locator")
        sources.add(event["source"].strip())
        if state == "expired":
            trace.append(dict(event, eliminated=0))
            continue
        if key not in available:
            issues.append("repeated probe" if key in laws else "repeated deterministic probe")
        if not t.get("eligible", True):
            issues.append("excluded experiment")
        available.discard(key)
        if state == "unavailable":
            trace.append(dict(event, eliminated=0))
            continue
        before = len(weights)
        weights = planner.observe(weights, key, event["value"])
        if not weights:
            issues.append("reading contradicts forecasts or prior observations")
        trace.append(dict(event, eliminated=before - len(weights)))
    worlds = list(weights)
    remaining = planner.budget - spent
    slots = HISTORY_LIMIT - len(observations)
    horizon = min(depth, slots)
    if remaining < 0:
        issues.append("budget overrun")
    result = dict(
        advisory_only=True,
        mode="review",
        probe=None,
        decision=None,
        scope="conditional on the supplied mechanisms, predictions and utilities",
        coverage=coverage,
        horizon=depth,
        receipt_slots=slots,
        effective_horizon=horizon,
        objective_mode=objective_mode,
        objective=case["objective"],
        metric=case["metric"],
        target=case["target"],
        history=trace,
        survivors=worlds,
        spent=spent / planner.unit,
        remaining=max(0, remaining / planner.unit),
        issues=issues,
        ranking=[],
    )
    if laws:
        result["assumption"] = "distinct probe readings are conditionally independent given the world"
    if coverage == "challenged":
        issues.append(
            "repair missing mechanisms or disputed forecasts before selection"
        )
    if issues:
        return result
    total, perfect, base, terminal = planner.terminal(weights, False)
    posterior = {w: m / total for w, m in weights.items()}
    common = base == perfect
    regret = max(
        (planner.ideal[w] - planner.payoff[terminal][w]) / planner.unit
        for w in worlds
    )
    result.update(
        posterior=posterior,
        value_if_stop=0.0 if agreement and not common else base / (total * planner.unit),
        best_if_forced=terminal,
        max_regret_if_stop=regret,
    )
    if common:
        result.update(mode="decide", decision=terminal, reason="common optimum")
        return result
    if not horizon:
        result.update(mode="unresolved", reason="history_full")
        return result
    # With exactly two deterministic worlds, useful experiments all lead to
    # the same two singleton posteriors. Only their charges and risk differ.
    if shortlist and len(worlds) == 2 and available.isdisjoint(laws):
        a, b = worlds
        keys = []
        affordable = False
        for key in available:
            t = case["probes"][key]
            if not t.get("eligible", True) or planner.debit[key] > remaining:
                continue
            affordable = True
            if t["predictions"][a] == t["predictions"][b]:
                continue
            loss = t.get("risk", 0)
            keys.append(
                (
                    planner.debit[key] + planner.loss[key],
                    loss,
                    -t.get("reversibility", 1),
                    t["cost"],
                    key,
                )
            )
        result.update(route="two-world scan", separating_options=len(keys))
        if not keys:
            result.update(
                mode="unresolved",
                reason="no separating prediction"
                if affordable
                else "no affordable eligible probe",
            )
            return result
        available = {min(keys)[-1]}
    net, rows = planner.rank(weights, remaining, available, horizon, agreement)
    result["ranking"] = rows
    if net > 0:
        result.update(
            mode="experiment", probe=rows[0]["probe"], reason="positive net value"
        )
    else:
        reason = (
            "no affordable eligible probe"
            if not rows
            else (
                "no separating prediction"
                if all(len(r["outcomes"]) == 1 for r in rows)
                else "no positive net value in search horizon"
            )
        )
        result.update(mode="unresolved", reason=reason)
    return result


def policy(case, observations, *, depth=2):
    """Simulation bridge only. The evaluator supplies the terminal decision."""
    out = advise(case, observations, depth=depth)
    if out["mode"] == "review":
        raise ValueError("unusable evidence history")
    return out["probe"] or "stop"
