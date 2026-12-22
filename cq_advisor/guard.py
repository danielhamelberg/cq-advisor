"""Post-freeze input checks at the packaged CLI boundary. No audit authority."""

import re
import unicodedata
from . import metrics, robust, recognize


def source_check(case, observations=(), *, shortcut=False):
    robust.validate(case)
    variants = {}
    for p in case["probes"]:
        name = p["source"]
        key = " ".join(unicodedata.normalize("NFKC", name).casefold().split())
        if name != name.strip() or variants.setdefault(key, name) != name:
            raise ValueError(
                "ambiguous source names, verify and supply distinct canonical IDs"
            )
    return (recognize.recommend if shortcut else robust.solve)(case, observations)


BLOCK = re.compile(
    r"\b(?:decline\w*|decreas\w*|drop\w*|fell|fall\w*|lost|loss|lower|lowest|smallest|"
    r"fewest|worst|minimi[sz]\w*|shrank|deterior\w*|"
    r"exclud\w*|except|omit\w*|excluding|outside|restrict\w*|limited to|at least|at most|"
    r"not (?:yet )?(?:chosen|decided|agreed|settled|specified|defined)|yet to (?:decide|choose)|"
    r"undecided|disagree\w*|no consensus|uncertain|unsettled|unsure|no choice|"
    r"between [a-d] and [a-d]|only (?:channels? )?[a-d]|(?:not|ignore|skip|without) (?:channel )?[a-d])\b"
)
PER = re.compile(
    r"\b(?:per|ratio|percentage|percent|share|divided|relative|return on|rate|over|for each|for every)\b|[/\\%]"
)
MONEY = re.compile(
    r"\b(?:net|revenue|spend|expenses|income|contribution|profit|earnings|proceeds|margin)\b"
)
WITHDRAWAL = re.compile(
    r"\b(?:ignore|forget|withdraw|dropped its|do not use|regardless of|"
    r"drop the (?:request|forecast|requirement))\b[^.,;:?!]*"
)


def assess(rows, briefs, interpretations=None):
    """Stop explicit unsupported requests before considering a host interpretation."""
    result = metrics.assess(rows, briefs)
    pending = []
    for i, (q, row) in enumerate(zip(briefs, result["results"], strict=True)):
        s = q.casefold().replace("-", " ")
        # A retired metric in a separate clause should not change the unit of
        # the live metric. Still check exclusions and indecision on the full text.
        active = WITHDRAWAL.sub(" ", s)
        direction = re.sub(
            r"\b(?:dropped its|drop the (?:request|forecast|requirement))\b", " ", s
        )
        if BLOCK.search(direction) or (MONEY.search(active) and PER.search(active)):
            row.update(
                reason="check direction, restrictions, scale or unsettled preference before ranking",
                label="Q",
                leaders=[],
                mode="clarify",
            )
        elif row["label"] == "?":
            pending.append(i)
    if interpretations is not None:
        if (
            type(interpretations) is not list
            or len(interpretations) != len(pending)
            or any(
                type(k) is not str or k not in (*metrics.NAMES, "Q")
                for k in interpretations
            )
        ):
            raise ValueError("supply one V, R, G, M or Q per unblocked review index")
        for i, k in zip(pending, interpretations, strict=True):
            result["results"][i].update(
                label=k,
                inferred=True,
                reason="external interpretation, unverified",
                leaders=result["metrics"][k]["leaders"] if k != "Q" else [],
                mode="conditional" if k != "Q" else "clarify",
            )
    result["review_indices"] = pending if interpretations is None else []
    result["scope"] = (
        "Heuristic interpretation only. Check the requested objective, period, row scope and units before use."
    )
    return result
