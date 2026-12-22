"""Check a finite work order batch and allocate at most two recommended changes."""

import re
from .plan import require

PAIR = r"(?:0[0-6]|1[2-6]|2[3-6]|3[4-6]|4[56]|56)"


def validate(batch):
    require(type(batch) is list and len(batch) == 6, "need six work orders")
    for item in batch:
        require(
            type(item) is dict and set(item) == {"note", "current", "change", "weight"},
            "need note, current, change and weight",
        )
        for field in ("note", "current", "change"):
            text = item[field]
            require(
                type(text) is str
                and text.isascii()
                and text.isprintable()
                and text.strip() == text
                and "|" not in text
                and 0 < len(text) <= (90 if field == "note" else 36),
                "need short printable ASCII fields without vertical bars",
            )
        require(
            item["current"] != item["change"]
            and type(item["weight"]) is int
            and 1 <= item["weight"] <= 9,
            "distinct proposals and weight 1 to 9 required",
        )


def select(batch, command):
    validate(batch)
    require(type(command) is str, "need a command string")
    if re.fullmatch("P " + PAIR, command):
        return [int(i) for i in command[2:] if i != "0"]
    require(
        re.fullmatch("R [01]{6}", command),
        "expected P and padded pair or R and six binary marks",
    )
    chosen = [i for i, v in enumerate(command[2:]) if v == "1"]
    top = sorted(chosen, key=lambda i: (-batch[i]["weight"], i))[:2]
    return sorted(i + 1 for i in top)
