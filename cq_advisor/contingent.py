"""Plan one observation or stop, given a finite set of possible states."""

from functools import lru_cache
from itertools import product

METHODS = ("direct", "greedy", "cheap", "base", "standalone", "reserve", "adverse")
SCENARIOS = tuple(product((1, 2, 3), repeat=2))


def require(ok, message="invalid case"):
    if not ok:
        raise ValueError(message)


def validate(case):
    def numbers(a, n, low, high):
        return (
            type(a) is list
            and len(a) == n
            and all(type(v) is int and low <= v <= high for v in a)
        )

    require(
        type(case) is dict
        and case.keys() == {"weights", "payoffs", "checks", "fees", "limit"}
    )
    w, actions, checks = case["weights"], case["payoffs"], case["checks"]
    require(
        type(w) is list and 3 <= len(w) <= 8 and numbers(w, len(w), 1, 10),
        "need 3 to 8 positive state weights",
    )
    require(
        type(actions) is list
        and 2 <= len(actions) <= 5
        and all(numbers(row, len(w), -100, 100) for row in actions),
        "invalid terminal payoffs",
    )
    require(
        type(checks) is list
        and 2 <= len(checks) <= 6
        and all(
            type(row) is str and len(row) == len(w) and not set(row) - set("01")
            for row in checks
        ),
        "invalid binary checks",
    )
    require(numbers(case["fees"], len(checks), 1, 10), "invalid check fees")
    require(
        type(case["limit"]) is int and 1 <= case["limit"] <= min(3, len(checks)),
        "invalid check limit",
    )


def engine(case):
    """Integer numerators in original weight units. A fixed state governs all readings."""
    w = case["weights"]
    limit = case["limit"]
    masks = tuple(
        sum((v == "1") << j for j, v in enumerate(bits)) for bits in case["checks"]
    )

    @lru_cache(None)
    def terminal(mask):
        ids = [j for j in range(len(w)) if mask >> j & 1]
        mass = sum(w[j] for j in ids)
        pay = [0] + [sum(w[j] * row[j] for j in ids) for row in case["payoffs"]]
        value = max(pay)
        return mass, value, pay.index(value) - 1

    def options(mask, used, rates, last=False):
        step = used.bit_count()
        mass, base, _ = terminal(mask)
        values = {-1: base}
        if step >= limit:
            return values
        for i, bits in enumerate(masks):
            yes = mask & bits
            no = mask ^ yes
            # A constant check can still advance a changing price schedule.
            # Forbid only earlier purchases, including their original IDs.
            if used >> i & 1:
                continue

            def value(part):
                if not part:
                    return 0
                return (
                    terminal(part)[1] if last else best(part, used | (1 << i), rates)[0]
                )

            values[i] = value(yes) + value(no) - mass * case["fees"][i] * rates[step]
        return values

    @lru_cache(None)
    def best(mask, used, rates):
        values = options(mask, used, rates)
        chosen = max(values, key=values.get)
        return values[chosen], chosen

    return terminal, options, best


def choose(case, method):
    validate(case)
    require(method in METHODS, "unknown policy")
    if method == "direct":
        return None
    if method == "cheap":
        return min(
            (i for i, row in enumerate(case["checks"]) if len(set(row)) > 1),
            key=lambda i: case["fees"][i],
            default=None,
        )
    terminal, options, best = engine(case)
    mask = (1 << len(case["weights"])) - 1
    try:
        table = options(mask, 0, (1, 1, 1), last=method == "greedy")
        optimum = max(table.values())
        ties = [i for i, v in table.items() if v == optimum]
        chosen = ties[0]
        if len(ties) > 1:
            if method in ("standalone", "adverse"):
                one = options(mask, 0, (1, 1, 1), last=True)
                chosen = (max if method == "standalone" else min)(ties, key=one.get)
            if method == "reserve":
                regret = {i: 0 for i in ties}
                for p, q in SCENARIOS:
                    alternatives = options(mask, 0, (1, p, q))
                    ideal = max(alternatives.values())
                    for i in ties:
                        regret[i] = max(regret[i], ideal - alternatives[i])
                chosen = min(ties, key=regret.get)
        return None if chosen < 0 else chosen
    finally:
        terminal.cache_clear()
        best.cache_clear()
