"""Review bounded English requests against the exact clause cited by a host.

This is conditional evidence for arithmetic. No model is called, no authority
is conferred, and a high lexical score cannot establish the owner's intent.
"""

import re
from .metrics import rankings, validate as validate_rows

CODES = frozenset(f"{k}{i}" for k in "VRGM" for i in "12") | {"Q0"}


def validate(rows, terms, briefs):
    validate_rows(rows, ["check"])
    if (
        type(terms) is not list
        or len(terms) != 4
        or any(
            type(t) is not str
            or len(t) > 30
            or not re.fullmatch(r"[a-z]+(?:[ -][a-z]+){0,2}", t)
            for t in terms
        )
        or len(set(terms)) != 4
    ):
        raise ValueError("four distinct short English field names required")
    if (
        type(briefs) is not list
        or not 1 <= len(briefs) <= 32
        or any(
            type(q) is not list
            or len(q) != 2
            or any(
                type(s) is not str
                or not s.isprintable()
                or not s.strip()
                or len(s) > 120
                or "<|" in s
                for s in q
            )
            for q in briefs
        )
    ):
        raise ValueError("one to 32 two-clause requests required")


def has(s, pattern):
    return bool(re.search(r"\b(?:" + pattern + r")\b", s))


def named(s, term):
    word = re.escape(term.replace("-", " "))
    if word.endswith("y"):
        word = "(?:" + word + "|" + word[:-1] + "ies)"
    return has(s, word + "(?:s|es)?")


def analyze(clause, terms):
    s = clause.casefold().replace("’", "'").replace("-", " ")

    def verdict(status, reason, options=""):
        return dict(status=status, reason=reason, compatible=list(options))

    if has(
        s, r"except|exclud\w*|omit|skip|without|ignore|only|not|between"
    ) and re.search(r"\b[A-D]\b", clause):
        return verdict("block", "restricted alternatives")
    if has(
        s,
        r"unresolved|undecided|disagree\w*|disput\w*|conflict\w*|no (?:consensus|decision|agreement|priority|preference|definition)|(?:not|\w+n't|never) (?:yet )?(?:agreed|decided|settled|specified|defined|chosen)|still (?:debating|open|split)|yet to (?:agree|choose|decide)|neither (?:side|has|takes)",
    ):
        return verdict("block", "priority unsettled")
    if has(
        s,
        r"withdraw\w*|cancelled|canceled|retired|abandon\w*|supersed\w*|rescinded|obsolete|discard\w*|overruled|rejected|no longer|ruled out|nonbinding|for (?:background|context|reference) only|not (?:a |the |our )?(?:goal|criterion|priority|target|measure|metric|objective|basis|rule|decid\w*|binding|used|relevant)|irrelevant|does not (?:count|matter|decide)|ignore|disregard|do not (?:use|rank|consider)|don't (?:use|rank|consider)|leave out|forget|previously|used to|last time|old (?:priority|goal|metric|rule)",
    ):
        return verdict("inactive", "withdrawn or background clause")
    s = re.split(
        r"\b(?:instead of|rather than|regardless of|not based on|as opposed to)\b|,\s*not\b",
        s,
    )[0]
    if has(
        s,
        r"relative(?:ly)?|percent (?:increase|change|growth)|percentage (?:increase|change|growth)|multiplicative|fold|ratio of rates|roi|roas|return on|margin (?:percentage|rate)|profit margin|average|per (?:dollar|euro|hour)|median|at least|at most|above \d+|below \d+|under \d+|more than \d+|less than \d+|must exceed|only if|subject to|unless|provided that|conditional on|minimum|smallest|fewest|lowest|least|lower|decline\w*|decrease\w*|drop\w*|worst|lost|loss|fall\w*|fell|minimi[sz]\w*|reduce|forecast\w*|next (?:week|month|quarter|period|year)|unique|repeat|adjusted|lifetime|refunded|outside|exclud\w*|except|limited to|restricted|neither|either|or|versus|equally",
    ):
        return verdict("block", "possible unsupported measure, direction or condition")
    exposure = named(s, terms[0]) or has(
        s, r"visits?|visitors?|traffic|opportunities|attempts?"
    )
    success = named(s, terms[1]) or has(
        s,
        r"orders?|sales|purchases?|conversions|success(?:es)?|completions?|wins?|transactions?|resolutions?",
    )
    gross = named(s, terms[2]) or has(
        s, r"revenue|income|earnings|proceeds|receipts|value|benefits?"
    )
    expense = named(s, terms[3]) or has(
        s, r"spending|spend|costs?|outlay|expenses?|charges?|fees?"
    )
    money = has(s, r"net|profit|contribution|surplus|balance|remainder|payoff")
    rate = (
        has(
            s,
            r"rates?|ratio|fraction|share|proportion|percentage|percent|efficien\w*|conversion|convert\w*|yield|per|divided by|out of|in every|for every|for each",
        )
        or "/" in s
        or "%" in s
    )
    move = has(
        s,
        r"change\w*|increas\w*|improv\w*|gains?|gained|lift|jump\w*|grow\w*|grew|climb\w*|difference|rise|rose|rising|risen|movement|progress|swing|boost|advance\w*|delta|points?",
    )
    point = has(s, r"points?|absolute|minus|subtract\w*|difference")
    prior = has(
        s,
        r"prior|previous|last (?:period|quarter|month|year)|earlier|old|baseline|before",
    )
    directive = has(
        s,
        r"choose|select|award|identify|favor|rank|pick|prefer|prioriti[sz]e|use|want|need|winner|wins?|who|which|must|leader|top|best|lead\w*|most|greatest|largest|highest|maximi[sz]\w*|biggest|only|counts|decides|governs|based on",
    )
    provisional = has(
        s,
        r"suggest\w*|propos\w*|consider\w*|might|previous|last time|earlier|example|context|mentioned|historical\w*|background|draft|report\w*|not|never",
    )

    def claim(k, reason, certain):
        return verdict(
            "direct" if certain and directive and not provisional else "review",
            reason,
            k,
        )

    if money or (gross and expense):
        if (
            has(
                s,
                r"per|divided|percentage|percent|ratio|rate|fraction|share|margin|relative",
            )
            or "/" in s
            or "%" in s
            or move
            or prior
        ):
            return verdict("block", "scale or period of monetary objective")
        return claim(
            "M",
            "monetary remainder",
            (money and has(s, r"net|profit|contribution|surplus"))
            or has(s, r"minus|less|subtract\w*|after|deduct\w*|remaining|remains|kept"),
        )
    if gross or expense:
        if has(s, r"after|left|kept|retain\w*|remains|remaining"):
            return claim("M", "possible remainder", False)
        return verdict(
            "block" if directive else "neutral", "money without a supported net amount"
        )
    if move or (prior and point):
        if not (rate or (exposure and success)):
            return verdict("block", "change in quantity without a rate")
        if not point:
            return verdict("review", "change in rate, scale uncertain", "G")
        return claim(
            "G",
            "point change in a rate",
            has(s, r"points?|absolute|difference|minus|subtract\w*"),
        )
    if prior:
        return verdict("block" if directive else "neutral", "prior period alone")
    if rate:
        if (
            success
            and has(
                s, r"share of (?:all |the )?(?:current )?(?:orders|sales|successes)"
            )
            and not exposure
        ):
            return claim("V", "share of common total", False)
        return claim(
            "R",
            "current fraction",
            has(s, r"rates?|conversion")
            or (
                exposure
                and (success or has(s, r"share|percentage|proportion|fraction"))
            ),
        )
    if exposure and success:
        return claim("R", "opportunity to success relationship", False)
    if success:
        return claim(
            "V",
            "current count",
            has(
                s,
                r"number|total|count|many|volume|most|largest|highest|greatest|more|quantity|maximum",
            ),
        )
    if exposure and has(s, r"became|yielded|turn\w*|result\w*|successful|ending|ended"):
        return claim("R", "outcomes among opportunities", False)
    if has(
        s,
        r"successful|completed|sold|settled|closed|delivered|resolved|finished|converted|handled",
    ):
        return verdict("review", "possible quantity or fraction", "VR")
    return verdict("neutral", "no objective evidence")


def screen(terms, brief):
    evidence = [analyze(s, terms) for s in brief]
    supported = [k + str(i) for i, e in enumerate(evidence, 1) for k in e["compatible"]]
    if any(e["status"] == "block" for e in evidence) or not supported:
        mode = "clarify"
        options = []
    elif len({s[0] for s in supported}) > 1 and len({s[1] for s in supported}) > 1:
        mode = "clarify"
        options = []
    elif len(supported) == 1 and any(e["status"] == "direct" for e in evidence):
        mode = "conditional"
        options = supported
    else:
        mode = "review"
        options = supported
    return dict(mode=mode, options=options, evidence=evidence)


def review(rows, terms, briefs, replies=None):
    validate(rows, terms, briefs)
    items = [screen(terms, b) for b in briefs]
    pending = [i for i, r in enumerate(items) if r["mode"] == "review"]
    if replies is not None:
        if (
            type(replies) is not list
            or len(replies) != len(pending)
            or any(type(t) is not str or t not in CODES for t in replies)
        ):
            raise ValueError("one metric plus cited clause or Q0 per pending request")
        for i, k in zip(pending, replies, strict=True):
            r = items[i]
            if k in r["options"]:
                r.update(
                    mode="conditional",
                    options=[k],
                    basis="supplied interpretation agrees with a clue",
                )
            else:
                r.update(
                    mode="clarify",
                    options=[],
                    basis="clarification or missing support for interpretation",
                )
    scores = rankings(rows)
    names = [
        f"current {terms[1]} count",
        f"current {terms[1]} per {terms[0]}",
        "rate change in percentage points",
        f"current {terms[2]} minus {terms[3]}",
    ]
    for k, name in zip("VRGM", names, strict=True):
        scores[k]["metric"] = name
    for i, r in enumerate(items):
        k = r["options"][0] if r["mode"] == "conditional" else None
        r["code"] = k
        r["leaders"] = scores[k[0]]["leaders"] if k else []
        r["clause"] = briefs[i][int(k[1]) - 1] if k else None
    return dict(
        advisory_only=True,
        results=items,
        metrics=scores,
        review_indices=pending if replies is None else [],
        scope="A matching clause is a clue only. Check direction, constraints and units with the actual owner.",
    )
