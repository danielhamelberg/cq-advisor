"""Scoped objective evidence and exact arithmetic on a bounded channel report."""

from fractions import Fraction
import re

NAMES = {
    "V": "current order count",
    "R": "current orders per visit",
    "G": "change in orders per visit in percentage points",
    "M": "current revenue less current spend",
}
CLUES = {
    "G": r"percentage[- ]point|point (?:gain|increase|improvement|lift|change)|(?:gain\w*|increase\w*|improve\w*|lift|jump|growth|change|rose|risen|climb\w*|grew|progress|movement|difference)\b",
    "M": r"net (?:contribution|income|return|revenue|profit|earnings|proceeds)|\bprofit\b|contribution(?: margin)?\b|(?:revenue|sales|income|takings|receipts) (?:less|minus|after|net of|above) (?:current |its |the )?(?:spend|cost|expense)|after (?:ad |its )?(?:spend|costs|expenses)",
    "R": r"conver(?:sion|t|ts|ting)\b|orders? (?:per|over|to|divided by|for (?:each|every)) (?:(?:\d+|hundred|thousand) )?visits?|(?:fraction|share|proportion|percentage|percent|ratio) of (?:its |current )?(?:visits|traffic|visitors)|(?:visits|visitors) (?:became|led to|turned into|resulted in|ended in)|order rate",
    "V": r"orders?\b|order (?:volume|count|total)|conversions\b|purchases\b|transactions\b",
}
NEGATIVE = re.compile(
    r"\b(?:do not use|ignore|disregard|forget|avoid|exclude|instead of|rather than|not|never|no longer|without regard to|regardless of|withdraw|dropped|drop the)\b[^,.;:!?]*",
    re.I,
)
CONFLICT = re.compile(
    r"\b(?:undecided|unresolved|unclear|ambiguous|disagree\w*|disput\w*|conflict\w*|unsettled|"
    r"unspecified|undefined|unconfirmed|either|or|versus|vs|both|equally|"
    r"no (?:consensus|decision|agreement|priority|metric|definition|clear|preference)|"
    r"(?:haven't|hasn't|have not|has not|not) (?:agreed|decided|specified|defined|chosen|settled)|"
    r"torn between|at least|at most|minimum|maximum spend|subject to|provided that|conditional on|unless)\b"
)
OTHER = re.compile(
    r"\b(?:relative|percent growth|profit margin|margin percentage|average order|cost per|return on|roi|roas|"
    r"lowest|smallest|fewest|decline|drop|decrease|fell|fall|worst|least|previous|prior|last period|"
    r"lifetime|retained|repeat|refund\w*|unique|gross|only if|must also|adjusted|forecast)\b"
)


def validate(rows, briefs):
    if type(rows) is not dict or set(rows) != set("ABCD"):
        raise ValueError("four channels A to D required")
    for row in rows.values():
        if (
            type(row) is not list
            or len(row) != 6
            or any(type(n) is not int or not 0 <= n <= 10**9 for n in row)
        ):
            raise ValueError("six bounded nonnegative integer values required")
        p, a, v, b, _, _ = row
        if not p or not v or a > p or b > v:
            raise ValueError("visits must be positive and cover orders")
    if (
        type(briefs) is not list
        or not 1 <= len(briefs) <= 32
        or any(
            type(q) is not str
            or not q.isprintable()
            or "<|" in q
            or not 1 <= len(q.strip()) <= len(q) <= 240
            for q in briefs
        )
    ):
        raise ValueError("supply one to 32 short printable briefs")


def rankings(rows):
    measures = {key: {} for key in NAMES}
    for name in sorted(rows):
        p, a, v, b, income, cost = rows[name]
        r = Fraction(b, v)
        for key, x in zip(
            NAMES, [b, r, 100 * (r - Fraction(a, p)), income - cost], strict=True
        ):
            measures[key][name] = x
    return {
        key: dict(
            metric=NAMES[key],
            values={name: str(n) for name, n in values.items()},
            leaders=[name for name, n in values.items() if n == max(values.values())],
        )
        for key, values in measures.items()
    }


def lexical(q):
    """Simple keyword baseline. Full string including negated phrases."""
    return next((k for k, pattern in CLUES.items() if re.search(pattern, q, re.I)), "Q")


def detect(q):
    """Return a provisional label, Q for an explicit conflict or ? for review."""
    raw = q
    q = q.translate(
        str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ’-", "abcdefghijklmnopqrstuvwxyz' ")
    )
    # Keep offsets stable so matched evidence is inspectable in the source.
    retired = re.search(
        r"\b(?:is|was|has been) (?:retired|withdrawn|rescinded|superseded)\b", q
    )
    active = " " * retired.end() + q[retired.end() :] if retired else q
    active = NEGATIVE.sub(lambda m: " " * len(m[0]), active)
    spans = {
        label: [m.span() for m in re.finditer(r"\b(?:" + pat + ")", active)]
        for label, pat in CLUES.items()
    }
    signals = {
        k: [{"start": i, "stop": j, "phrase": raw[i:j]} for i, j in ranges]
        for k, ranges in spans.items()
        if ranges
    }

    def emit(label, why):
        return dict(label=label, reason=why, signals=signals)

    if CONFLICT.search(active) or re.search(
        r"\b(?:have yet to|neither has priority|haven't|hasn't|not agreed|no one has chosen)\b",
        q,
    ):
        return emit("Q", "possible unresolved priority or qualification")
    if re.search(
        r"\b(?:multiple[s]?|relative|roi|roas|profit margin|margin percentage|unique visitors?|new visitors?|forecast|repeat|refunds?|median|average order|lifetime|return on|cost per|items ordered|gross revenue only)\b",
        active,
    ):
        return emit("Q", "measure or population outside the report")
    if not signals and not re.search(
        r"\b(?:orders?|visits?|spend|revenue|cost|traffic|efficiency|volume|yield|rate|purchase\w*|sales|money|dollars?|balance|margin|customers?|income|earned|made|bought|checkout\w*|buyers?)\b",
        active,
    ):
        return emit("Q", "no evidence for an available objective")
    if (
        "R" in signals
        and "M" not in signals
        and re.search(
            r"\b(?:points?\b|(?:current|new|latest|today)[^.?!]*minus (?:the )?(?:earlier|prior|old|previous)|subtract (?:the )?(?:previous|prior|old)|difference between)",
            active,
        )
    ):
        return emit("G", "rate difference or explicit point scale")
    if (
        OTHER.search(active)
        or re.search(r"\b(?:but|except|instead|only|not|rather than|instead of)\b", q)
        and not re.search(r"[,;:.]", q)
    ):
        return emit("?", "check period, comparison, qualification or negation")
    if "G" in signals:
        if (
            "M" not in signals
            and "R" in signals
            and re.search(r"point|absolute|difference", active)
        ):
            return emit("G", "change in rate with explicit scale")
        return emit("?", "check level versus change and comparison scale")
    if "M" in signals:
        if "R" in signals or "V" in signals:
            return emit("?", "several objectives appear")
        return emit("M", "net amount")
    if re.search(
        r"\b(?:revenue|cost|spend|expenses|income|sales|budget|price)\b", active
    ):
        return emit("?", "financial terms need interpretation")
    if "R" in signals:
        if "V" in signals and not re.search(
            r"orders? (?:per|over|to|divided by|for )", active
        ):
            return emit("?", "rate or volume")
        return emit("R", "rate or traffic fraction")
    if "V" in signals and not re.search(
        r"\b(?:rate|per|ratio|traffic|visits|efficien\w*|percent\w*|share)\b", active
    ):
        return emit("V", "count without a denominator")
    return emit("?", "no supported objective established")


def assess(rows, briefs, interpretations=None):
    """Advisory only. Never resolve a contested priority via a lucky common winner."""
    validate(rows, briefs)
    grades = rankings(rows)
    pending = [detect(q) for q in briefs]
    need = [i for i, result in enumerate(pending) if result["label"] == "?"]
    if interpretations is not None and (
        type(interpretations) is not list
        or len(interpretations) != len(need)
        or any(type(k) is not str or k not in (*NAMES, "Q") for k in interpretations)
    ):
        raise ValueError("one V, R, G, M or Q per review index required")
    for i, k in zip(need, interpretations or []):
        pending[i].update(
            label=k, reason="external interpretation, unverified", inferred=True
        )
    for result in pending:
        k = result["label"]
        result["leaders"] = grades[k]["leaders"] if k in grades else []
        result["mode"] = {"?": "review", "Q": "clarify"}.get(k, "conditional")
    return dict(
        advisory_only=True,
        review_indices=need if interpretations is None else [],
        metrics=grades,
        results=pending,
    )
