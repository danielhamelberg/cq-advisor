"""Separating experiments for two finite-state indicators. No execution or audit authority."""

import re
from .plan import require

METRICS = ("time", "energy")
CHOICES = (*METRICS, "ask")
WORDS = {
    "time": r"\b(?:time|duration|took|taking|length|short\w*|long\w*|slot\w*|ticks?|steps?|cycles?|late\w*|earl\w*|quick\w*|speed\w*|fast\w*|slow\w*|soon\w*|delay\w*|wait\w*|runtime|elapsed|clock\w*|seconds?|minutes?|stopwatch|finish\w*|deadline\w*)\b",
    "energy": r"\b(?:energy|power\w*|battery|batteries|charg\w*|watt\w*|electri\w*|fuel|drain\w*|puls\w*|ones|1s|1 bits?|bright\w*|lit|highs?|consum\w*|draw\w*|joules?|activations?)\b",
}
OPEN = r"\b(?:unresolved|missing|unclear|tbd|unspecified|undecided|unsettled|blank|await\w*|pending|disagree\w*|conflict\w*|neither|cannot decide|no preference|no priority|no decision|no agreement|no winner|no ranking|do not know|not decided|not specified|not settled|still open|equally important)\b"
COMPLEX = r"\b(?:never|not|no|ignore\w*|obsolete|old|original\w*|instead|versus|vs|previous\w*|before|prior|cancel\w*|former\w*|abandon\w*|retir\w*|supersed\w*|discard\w*|withdraw\w*|unless|except|over|rather|either|only if|used to|irrelevant|changed|historical|dropped|replace\w*|reversed|new|both|either|but|however)\b|n't"


def check_note(note):
    require(
        type(note) is str
        and note.isascii()
        and note.isprintable()
        and 20 <= len(note.strip())
        and len(note) <= 240
        and "<" not in note
        and ">" not in note,
        "printable ASCII request required",
    )


def tags(note):
    check_note(note)
    return [k for k in METRICS if re.search(WORDS[k], note.lower())]


def lexical(note):
    words = tags(note)
    return words[0] if len(words) == 1 else "ask"


def gate(note):
    """Return a provisional label, or None to request one focused reading."""
    words = tags(note)
    s = note.lower()
    complicated = re.search(COMPLEX, s)
    if re.search(OPEN, s) and not re.search(
        r"\b(?:now|finally|settled on|updated|current\w*|approved|replaced|changed|resolved|but)\b",
        s,
    ):
        return "ask"
    if complicated:
        return None
    if len(words) == 1:
        return words[0]
    if not words and re.search(
        r"\b(?:ideal|best|good|nice|plan|deliver|carry|choose|pick|check|test|better|optimal)\b",
        s,
    ):
        return "ask"
    return None


def validate(A, B, cap):
    require(
        type(cap) is int and 4 <= cap <= 12, "limit of four to twelve slots required"
    )
    for machine in (A, B):
        require(
            type(machine) is list and 2 <= len(machine) <= 6,
            "expected two to six states",
        )
        for state in machine:
            require(
                type(state) is list
                and len(state) == 3
                and all(type(x) is int and 0 <= x < len(machine) for x in state)
                and state[2] in (0, 1),
                "expected transitions on 0,1 followed by the lamp bit",
            )


def cost(text, intent):
    return len(text) if intent == "time" else text.count("1")


def synthesize(A, B, cap, intent):
    validate(A, B, cap)
    require(intent in (*CHOICES, "invalid"), "unknown priority")
    result = dict(intent=intent, probe=None, forecast=None, follow=None)
    if intent not in METRICS:
        return result, 0
    # Keep one least expensive prefix for each pair per depth. Future savings
    # depend only on this pair and remaining depth. Empty probes are forbidden.
    active = {(0, 0): ""}
    best = None
    transitions = 0

    def key(text):
        return (cost(text, intent), len(text), text)

    for _ in range(cap):
        new = {}
        for (i, j), path in active.items():
            for bit in (0, 1):
                transitions += 1
                target = (A[i][bit], B[j][bit])
                word = path + str(bit)
                if target not in new or key(word) < key(new[target]):
                    new[target] = word
        for (i, j), word in new.items():
            a, b = A[i][2], B[j][2]
            if a != b and (best is None or key(word) < key(best)):
                best = word
                result.update(
                    probe=word,
                    forecast=str(a) + str(b),
                    follow="AB" if a == 0 else "BA",
                )
        if best and (intent == "time" or cost(best, intent) == 0):
            break
        active = new
    return result, transitions
