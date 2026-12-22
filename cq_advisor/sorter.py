"""Small rule language. No Python expressions, paths or executable strings."""

import re
from .plan import require

TERM = re.compile(
    r"(?:position [1-4] is [abc]|contains [abc]{2}|count [abc] (?:at least|equals) [1-3]|more [abc] than [abc]|first (?:equals|differs) last)"
)
WORD = re.compile("[abc]{4}")


def validate(case):
    require(
        type(case) is dict and set(case) == {"A", "B"}, "two visible rules required"
    )
    for rule in case.values():
        require(
            type(rule) is list and len(rule) == 3 and rule[1] in ("AND", "OR"),
            "two conditions joined by AND or OR required",
        )
        for term in (rule[0], rule[2]):
            require(
                type(term) is str
                and TERM.fullmatch(term)
                and (not term.startswith("more ") or term[5] != term[-1]),
                "unsupported condition",
            )


def _match(term, word):
    parts = term.split()
    if parts[0] == "position":
        return word[int(parts[1]) - 1] == parts[3]
    if parts[0] == "contains":
        return parts[1] in word
    if parts[0] == "count":
        count = word.count(parts[1])
        return count >= int(parts[-1]) if parts[2] == "at" else count == int(parts[-1])
    if parts[0] == "more":
        return word.count(parts[1]) > word.count(parts[3])
    return (word[0] == word[-1]) == (parts[1] == "equals")


def evaluate(case, word):
    validate(case)
    require(
        type(word) is str and WORD.fullmatch(word), "four letters a, b or c required"
    )
    digits = ""
    for key in ("A", "B"):
        first, op, second = case[key]
        x, y = _match(first, word), _match(second, word)
        digits += str(int(x and y if op == "AND" else x or y))
    return digits


def choose(case, words):
    require(
        type(words) is list and len(words) == 2, "two candidate measurements required"
    )
    predictions = [evaluate(case, w) for w in words]
    return dict(
        forecasts=predictions,
        index=next(
            (i for i, pair in enumerate(predictions) if pair[0] != pair[1]), None
        ),
    )


def decode(pair, reading):
    require(
        type(pair) is str
        and re.fullmatch("[01]{2}", pair)
        and type(reading) is int
        and reading in (0, 1),
        "invalid bit pair or reading",
    )
    return "ask" if pair[0] == pair[1] else "AB"[pair.index(str(reading))]
