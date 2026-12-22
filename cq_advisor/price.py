"""Plan an exact optional price inquiry against worst-case regret."""

from fractions import Fraction
from typing import NamedTuple
from .plan import require
from .rehearse import identity


class Option(NamedTuple):
    name: str
    quality: int
    units: int

    def value(self, p):
        return self.quality - self.units * p


def bounded(i, lo=0, hi=10**12):
    return type(i) is int and lo <= i <= hi


def windows(options, lo, hi):
    collection = []
    for a in options:
        left, right = lo, hi
        for b in options:
            extra = a.units - b.units
            gain = a.quality - b.quality
            if extra > 0:
                right = min(right, Fraction(gain, extra))
            elif extra < 0:
                left = max(left, Fraction(gain, extra))
            elif gain < 0:
                break
        else:
            if left <= right:
                collection.append(dict(name=a.name, lo=str(left), hi=str(right)))
    return collection


def advise(methods, baseline, horizon, cap, interval, ask=None):
    require(
        type(methods) is list and 2 <= len(methods) <= 16,
        "two to sixteen methods required",
    )
    require(
        bounded(horizon, 1, 1000000) and bounded(cap, 0, 10**18),
        "integer horizon and resource cap required",
    )
    require(
        type(interval) is list
        and len(interval) == 2
        and all(bounded(p) for p in interval)
        and interval[0] <= interval[1],
        "nonnegative integer price range required",
    )
    lo, hi = map(Fraction, interval)
    if ask is not None:
        require(
            type(ask) is dict
            and set(ask) == {"units", "fee"}
            and all(bounded(x) for x in ask.values()),
            "state both inquiry charges",
        )
    options = []
    names = set()
    excluded = []
    for r in methods:
        require(
            type(r) is dict
            and set(r) == {"name", "quality", "units", "setup"}
            and bounded(r["quality"], -(10**12))
            and bounded(r["units"])
            and bounded(r["setup"]),
            "invalid method",
        )
        k = identity(r["name"])
        require(
            k not in names and r["name"].strip() == r["name"],
            "distinct, trimmed names required",
        )
        names.add(k)
        option = Option(
            r["name"], horizon * r["quality"], r["setup"] + horizon * r["units"]
        )
        if option.units <= cap:
            options.append(option)
        else:
            excluded.append(option.name)
    require(any(baseline == r["name"] for r in methods), "unknown baseline")
    out = dict(
        advisory_only=True,
        excluded=excluded,
        baseline=baseline,
        cap=cap,
        horizon=horizon,
        interval=interval,
        windows=windows(options, lo, hi),
        inquiry=None,
        selected=None,
        scope="Minimize worst regret among deterministic choices for one common price with fixed outcomes. An inquiry must reveal price exactly. Regret compares with free price information at the original budget. All modeled costs are charged. No actions, approvals or external contact.",
    )
    if not options:
        return dict(out, mode="unresolved", reason="no affordable method")

    def envelope(p, arms):
        return max(a.value(p) for a in arms)

    def fixed_key(a):
        regrets = [envelope(p, options) - a.value(p) for p in (lo, hi)]
        return max(regrets), a.name != baseline, a.units, a.name

    chosen = min(options, key=fixed_key)
    worst = fixed_key(chosen)[0]
    out.update(
        fixed=dict(name=chosen.name, worst=str(worst), units=chosen.units),
        fixed_regrets={r.name: str(fixed_key(r)[0]) for r in options},
    )
    remaining = (
        [] if ask is None else [a for a in options if a.units + ask["units"] <= cap]
    )
    if remaining:
        intersections = {lo, hi}
        for i, a in enumerate(remaining):
            for b in remaining[:i]:
                if a.units != b.units:
                    p = Fraction(a.quality - b.quality, a.units - b.units)
                    if lo < p < hi:
                        intersections.add(p)

        def penalty(p):
            return (
                ask["fee"]
                + ask["units"] * p
                + envelope(p, options)
                - envelope(p, remaining)
            )

        worst_price = max(sorted(intersections), key=penalty)
        inquiry = penalty(worst_price)
        out["inquiry"] = dict(
            worst=str(inquiry),
            price_at_worst=str(worst_price),
            windows=windows(remaining, lo, hi),
            fee=ask["fee"],
            units=ask["units"],
            price_checks=len(intersections),
            remaining=cap - ask["units"],
            lost_options=[a.name for a in options if a not in remaining],
        )
        if inquiry < worst:
            return dict(
                out,
                mode="clarify",
                worst=str(inquiry),
                regret_reduction=str(worst - inquiry),
                question="What value should one additional resource unit have in the agreed performance units?",
            )
    return dict(
        out,
        mode="conditional",
        selected=chosen.name,
        worst=str(worst),
        regret_reduction="0",
    )
