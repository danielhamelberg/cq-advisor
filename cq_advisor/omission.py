"""Price a single attempt to falsify unanimous predictions using previous errors."""

from fractions import Fraction


def integer(v, minimum=0, maximum=10**9):
    return type(v) is int and minimum <= v <= maximum


def validate(batches, prices, budget, reward, penalty):
    if (
        type(prices) is not dict
        or not 1 <= len(prices) <= 16
        or any(
            type(k) is not str
            or k in ("accept", "defer")
            or not k.isidentifier()
            or len(k) > 60
            or not integer(p, 1)
            for k, p in prices.items()
        )
    ):
        raise ValueError("one to sixteen distinct positive-price tests required")
    if not integer(budget) or not integer(reward, 1) or not integer(penalty, 1):
        raise ValueError(
            "expected integer budget and positive reward and error penalty"
        )
    if type(batches) is not list or not 1 <= len(batches) <= 128:
        raise ValueError("one to 128 historical batches required")
    for row in batches:
        if type(row) is not dict or set(row) not in (
            {"n", "wrong", "caught"},
            {"n", "wrong", "caught", "false_alarm"},
        ):
            raise ValueError(
                "expected n, wrong, caught and optional false_alarm counts"
            )
        if not integer(row["n"], 1) or not integer(row["wrong"], 0, row["n"]):
            raise ValueError("invalid historical counts")
        for key, cap in (
            ("caught", row["wrong"]),
            ("false_alarm", row["n"] - row["wrong"]),
        ):
            if key == "false_alarm" and key not in row:
                continue
            if (
                type(row[key]) is not dict
                or set(row[key]) != set(prices)
                or any(not integer(v, 0, cap) for v in row[key].values())
            ):
                raise ValueError(
                    "complete matched counts required for every listed test"
                )


def compare(batches, prices, budget, *, reward=10, penalty=20):
    """Max regret compares to a decision maker who knows the batch distribution.

    No current labels or test outcomes enter the table. 'accept' only means
    modeling an unchanged proposal for this comparison. It is not approval.
    """
    validate(batches, prices, budget, reward, penalty)
    actions = ["defer", "accept"] + sorted(k for k in prices if prices[k] <= budget)
    history = []
    for row in batches:
        n = row["n"]
        wrong = row["wrong"]
        raw = reward * (n - wrong) - penalty * wrong
        scores = {"defer": Fraction(0), "accept": Fraction(raw, n)}
        for test in actions[2:]:
            gain = penalty * row["caught"][test] - reward * row.get(
                "false_alarm", {}
            ).get(test, 0)
            scores[test] = Fraction(raw + gain, n) - prices[test]
        history.append((n, max(scores.values()), scores))

    total = sum(n for n, _, _ in history)
    pooled = {k: sum(n * row[k] for n, _, row in history) / total for k in actions}
    floors = {k: min(row[k] for _, _, row in history) for k in actions}
    regret = {k: max(best - row[k] for _, best, row in history) for k in actions}

    def tie(k):
        return prices.get(k, 0), k != "defer", k

    empirical = min(actions, key=lambda k: (-pooled[k], tie(k)))
    cautious = min(actions, key=lambda k: (-floors[k], tie(k)))
    advisor = min(actions, key=lambda k: (regret[k], -pooled[k], tie(k)))
    return dict(
        advisory_only=True,
        mode="experiment"
        if advisor in prices
        else "unresolved"
        if advisor == "defer"
        else "no_extra_test",
        probe=advisor if advisor in prices else None,
        comparison=dict(empirical=empirical, cautious=cautious, advisor=advisor),
        historical_jobs=total,
        permitted=actions,
        estimates={
            k: dict(
                pooled=float(pooled[k]),
                minimum=float(floors[k]),
                worst_regret=float(regret[k]),
                price=prices.get(k, 0),
                gain_over_unchanged=float(pooled[k] - pooled["accept"]),
            )
            for k in actions
        },
        assumption="Only under the supplied historical regimes and matched verification. An unlisted cause may evade all tests. A contradiction requires review. No authorization is granted.",
    )
