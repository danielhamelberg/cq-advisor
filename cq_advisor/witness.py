"""Draft the next counterexample to two proposed display methods. Strings are data."""

from random import Random
from .plan import require

METHODS = ("advisor", "static", "shuffled", "random", "basic", "repeat", "idle")


def valid(text, n):
    return (
        type(text) is str and text.isascii() and text.isprintable() and len(text) <= n
    )


def validate(alphabet, cap, seed, history):
    require(
        valid(alphabet, 12)
        and len(alphabet) >= 4
        and len(set(alphabet)) == len(alphabet),
        "four to twelve distinct printable ASCII symbols",
    )
    require(type(cap) is int and 5 <= cap <= 18, "limit of five to eighteen characters")
    require(type(seed) is int and 0 <= seed <= 2147483647, "nonnegative 31-bit seed")
    require(
        type(history) is list and len(history) <= 20,
        "at most twenty distinct purchases",
    )
    seen = set()
    for i, row in enumerate(history):
        require(type(row) is list and len(row) == 3, "supply [input, left, right]")
        probe, a, b = row
        require(
            valid(probe, cap)
            and probe
            and not set(probe).difference(alphabet)
            and probe not in seen,
            "invalid or duplicate test",
        )
        require(valid(a, 100) and valid(b, 100), "printable ASCII displays only")
        require(i == len(history) - 1 or a == b, "stop on a discrepancy")
        seen.add(probe)
    return seen


def active_symbols(alphabet, history, seed, shuffle):
    outputs = [x[1] for x in history]
    if shuffle:
        Random((seed + 11) * 1009 + len(outputs)).shuffle(outputs)
    # A character missing, appearing, or moved at the edge can expose a
    # conventional distinction such as handling separators, padding or case.
    scores = {}
    for c in alphabet:
        impact = count = 0
        for (src, _, _), dst in zip(history, outputs):
            before = src.count(c)
            if not before:
                continue
            count += 1
            impact += 3 * (before != dst.count(c))
            impact += int(src.startswith(c) != dst.startswith(c))
            impact += int(src.endswith(c) != dst.endswith(c))
        scores[c] = (impact * 100 // max(1, count), -count)
    return sorted(alphabet, key=scores.get, reverse=True)


def fit(word, n):
    return (word * ((n + len(word) - 1) // len(word)))[:n]


def plan(method, alphabet, cap, seed, history):
    require(method in METHODS, "invalid method")
    seen = validate(alphabet, cap, seed, history)
    n = len(history)
    if n == 20 or method == "idle" or (n and history[-1][1] != history[-1][2]):
        return None, 0
    rng = Random(seed + 7919 * n)
    letters = list(alphabet)
    rng.shuffle(letters)
    mix = "".join(letters)
    # One shared exploration sequence. Reserve half the later probes
    # for transformations of relevant characters or boundaries.
    if method in ("advisor", "shuffled", "static"):
        if n < 3 or n % 2 == 1 or method == "static":
            j = n % 6
            if j == 0:
                primary = fit(mix, cap)
            elif j == 1:
                primary = fit("".join(c + c for c in mix), cap)
            elif j == 2:
                primary = mix[0] + fit(mix, cap - 1)[1:] + mix[0]
            elif j == 3:
                primary = mix[: 1 + (n // 6)]
            elif j == 4:
                primary = mix[0] * (cap // 2) + fit(mix[1:], cap - cap // 2)
            else:
                primary = fit(mix, cap - 1)
        else:
            leaders = active_symbols(mix, history, seed, method == "shuffled")
            index = (n // 2 - 2) % min(3, len(letters))
            x = leaders[index]
            y = leaders[-1]
            # Matched lengths keep the character bill predictable.
            control = fit(mix.replace(x, ""), cap)
            form = (n // 2 - 2) % 5
            if form == 0:
                primary = x * 2 + control[2:-1] + x
            elif form == 1:
                primary = control[:1] + x * (cap - 2) + control[-1:]
            elif form == 2:
                primary = x * cap
            elif form == 3:
                primary = fit(x + y, cap - 1) + x
            else:
                primary = control[:2] + x * 2 + control[4:]
    elif method == "basic":
        primary = alphabet[n % len(alphabet)] * (1 + n // len(alphabet))
    elif method == "repeat":
        primary = alphabet[n % len(alphabet)] * (cap - n // len(alphabet))
    else:
        primary = "".join(rng.choices(letters, k=rng.randint(1, cap)))
    tried = 1
    if primary not in seen:
        return primary, tried
    for _ in range(8):
        spare = "".join(rng.choices(letters, k=len(primary)))
        tried += 1
        if spare not in seen:
            return spare, tried
    # More than 20 distinct admissible words, even with four symbols.
    for i in range(21):
        spare = "".join(letters[(i // (4**j)) % 4] for j in range(3))
        tried += 1
        if spare not in seen:
            return spare, tried
    raise AssertionError("exhausted fallback")
