"""Compile printable input probes and identify a bounded Python CSV reader."""

import csv
from itertools import product
from string import punctuation
from .plan import require

FIELDS = ("delimiter", "quotechar", "escapechar", "doublequote", "skipinitialspace")
MODES = ("candidate", "adaptive", "fixed", "single", "cheap")


def validate(delimiters, quotes, escapes, limit):
    for alphabet, hi in ((delimiters, 4), (quotes, 3), (escapes, 6)):
        require(
            type(alphabet) is str
            and 2 <= len(alphabet) <= hi
            and set(alphabet) <= set(punctuation),
            "use two or more ASCII punctuation characters per role",
        )
    letters = delimiters + quotes + escapes
    require(len(letters) == len(set(letters)), "disjoint symbols required")
    require(
        type(limit) is int and 14 <= limit <= 38,
        "maximum characters must be between 14 and 38",
    )


def compile_tree(delimiters, quotes, escapes, limit, method):
    validate(delimiters, quotes, escapes, limit)
    require(method in MODES, "unknown policy")
    ds, qs, es = delimiters, quotes, escapes
    settings = [
        dict(zip(FIELDS, x))
        for x in product(ds, qs, [None, *es], [False, True], [False, True])
    ]
    count = 0
    header = " a" + ds + es + "a"
    gaps = "".join(d + " " for d in ds)
    # A pulse of four quotes has three distinct results. If quote processing
    # applies, it emits one or two symbols depending on the doublequote flag.
    pulses = [q * 4 for q in qs]
    prefix = pulses[0] + gaps
    partial = prefix + es + "a"
    universal = (
        pulses[0] + "".join(d + p for p in pulses[1:] for d in ds) + gaps + es + "a"
    )

    def query(pool, text, nextstep):
        nonlocal count
        if len(pool) == 1:
            return dict(answer=pool[0])
        if text is None:
            return dict(answer=None)
        require(
            0 < len(text) <= limit and text.isascii() and text.isprintable(),
            "invalid probe length",
        )
        by_output = {}
        for candidate in pool:
            result = tuple(next(csv.reader([text], **candidate)))
            by_output.setdefault(result, []).append(candidate)
            count += 1
        return dict(
            probe=text,
            branches=[
                dict(reading=list(result), next=nextstep(group))
                for result, group in by_output.items()
            ],
        )

    def stop(pool):
        return dict(answer=pool[0] if len(pool) == 1 else None)

    def fixed(pool, requests):
        if not requests:
            return stop(pool)
        return query(pool, requests[0], lambda left: fixed(left, requests[1:]))

    if method == "fixed":
        requests = (
            ([partial] + pulses[1:])
            if len(partial) <= limit
            else ([prefix, pulses[1] + "a" + es + "a"] + pulses[2:])
        )
        tree = fixed(settings, requests)
    elif method == "cheap":
        tree = fixed(settings, [header, *pulses[:2]])
    elif method == "single":
        tree = query(
            settings,
            universal
            if len(universal) <= limit
            else partial
            if len(partial) <= limit
            else header,
            stop,
        )
    else:
        first = header
        if method == "candidate":
            # Use as many quote pulses as fit jointly with the full header.
            for k in range(len(pulses), 0, -1):
                word = (
                    pulses[0]
                    + "".join(d + p for p in pulses[1:k] for d in ds)
                    + gaps
                    + es
                    + "a"
                )
                if len(word) <= limit:
                    first = word
                    break
        # Unmodeled escape characters can be exposed by spare capacity.
        # Avoid any delimiter, quote or escape already in the stated grammar.
        spare = "".join(x for x in punctuation if x not in ds + qs + es)
        if method == "candidate":
            added = spare[: limit - len(first)]
            first = first[:-1] + added + "a"
            spare = spare[len(added) :]

        def after(pool):
            if len(pool) == 1:
                return stop(pool)
            ds_left = {r["delimiter"] for r in pool}
            require(len(ds_left) == 1, "inconclusive header")
            left = [q * 4 for q in qs if any(r["quotechar"] == q for r in pool)]
            seq = next(iter(ds_left)).join(left)
            if (
                method == "candidate"
                and pool[0]["escapechar"] is None
                and len(seq) + 2 < limit
                and spare
            ):
                seq += "a" + spare[: limit - len(seq) - 2] + "a"
            return query(pool, seq, stop)

        tree = query(settings, first, after)
    return tree, count


def suggest(delimiters, quotes, escapes, limit, history=()):
    tree, count = compile_tree(delimiters, quotes, escapes, limit, "candidate")
    require(
        type(history) in (tuple, list) and len(history) <= 2, "up to two measurements"
    )
    receipts = set()
    result = dict(
        advisory_only=True,
        simulations=count,
        scope="One printable record, Python CSV reader, non-strict minimal quoting. Unlisted behaviors can agree. Check separately before relying on an inferred setting.",
    )
    for event in history:
        require(
            type(event) is dict
            and event.keys() == {"probe", "reading", "source"}
            and "probe" in tree
            and event["probe"] == tree["probe"],
            "unplanned probe",
        )
        source = event["source"]
        require(
            type(source) is str
            and source.isprintable()
            and 0 < len(source.strip()) <= 200
            and source.strip().casefold() not in receipts,
            "distinct receipts required",
        )
        receipts.add(source.strip().casefold())
        row = event["reading"]
        require(
            type(row) is list and all(type(x) is str for x in row),
            "one parsed row required",
        )
        tree = next((r["next"] for r in tree["branches"] if r["reading"] == row), None)
        if tree is None:
            return dict(
                result, mode="review", reason="reading outside forecasts", answer=None
            )
    if "probe" in tree:
        return dict(
            result,
            mode="experiment",
            probe=tree["probe"],
            predicted_outcomes=len(tree["branches"]),
        )
    return dict(
        result,
        mode="conditional" if tree["answer"] else "unresolved",
        answer=tree["answer"],
    )
