"""Plan stable ordering probes. A surviving spec is conditional on the contract."""

from functools import lru_cache
from itertools import permutations, product
from . import ordering as a

# The first two shapes form the universal pair proved in rank19/CONTROL.md.
# The other probes may finish sooner. Only use them as openers when every
# possible reply has a separating continuation in the same design family.
_FIRST = ((0, 0, 1), (None, 0, 1), (0, None, 1), (2, 0, 1), (0, 2, 1))
_SECOND = ((1, 1, 0), (0, 1, 1), (1, 1, None), (1, 2, 1), (1, 1, 2))
_SHAPES = (
    _FIRST,
    _SECOND,
    ((1, 1, 0), (0, 1, 0), (1, 1, None), (1, 2, 2), (1, 1, 2)),
    ((1, 1, 0), (None, 1, 0), (1, 1, None), (1, 2, 2), (1, 1, 2)),
    ((1, 1, 0), (None, 1, 0), (1, 1, None), (1, None, 2), (1, 1, 2)),
    ((1, 1, 1), (None, 1, 1), (1, None, 1), (1, 1, None), (0, 0, 0)),
    ((1, 1, 1), (None, 1, 1), (1, None, 1), (1, 1, None), (2, 0, 1)),
)
_SHORT, _MID = (
    sum(1 << i for i, k in enumerate(a.SPECS) if len(k) == n) for n in (1, 2)
)


def shapes(kind):
    if kind == "swap":
        yield _FIRST
        yield _SECOND
        return
    a.require(kind in ("paired", "broad"), "unknown designs")
    for shape in _SHAPES[:2] if kind == "paired" else _SHAPES:
        for cols in permutations(range(3)):
            for reverse in product((False, True), repeat=3):
                yield tuple(
                    tuple(
                        2 - r[j] if reverse[j] and r[j] is not None else r[j]
                        for j in cols
                    )
                    for r in shape
                )


@lru_cache(maxsize=3)
def bank(kind):
    # Identical unordered partitions buy the same information under this contract.
    distinct = {}
    for rows in dict.fromkeys(shapes(kind)):
        parts = tuple(sorted(a.partition(a.FULL, tuple(a.INDEX[r] for r in rows))))
        distinct.setdefault(parts, rows)
    return tuple(distinct.items())


def score(live, parts, balanced):
    done = 0
    collision = 0
    for part in parts:
        group = live & part
        n = group.bit_count()
        if n == 1:
            done |= group
        else:
            collision += n * (n - 1)
    singles = done.bit_count()
    weight = singles
    if balanced:
        # Put the same total design weight on each length. No hypothesis is eliminated.
        weight += 31 * (done & _SHORT).bit_count() + 3 * (done & _MID).bit_count()
    return weight, singles, -collision


def separates(live, parts):
    return all((p & live).bit_count() <= 1 for p in parts)


def choose(live, remaining, *, kind="broad", balanced=False, check=True):
    """Return a batch (or None), proposals scored and continuation checks."""
    n = live.bit_count()
    a.require(
        1 < n <= len(a.SPECS) and 0 < live <= a.FULL and remaining > 0,
        "nothing to plan",
    )
    pool = bank(kind)
    ranked = []
    for i, (parts, rows) in enumerate(pool):
        merit = score(live, parts, balanced)
        if merit[1] == n:
            return [list(r) for r in rows], i + 1, 0
        # A constant answer is useless even when more budget remains.
        if merit[2] > -n * (n - 1):
            ranked.append((merit, i))
    searches = 0
    for merit, i in sorted(ranked, key=lambda entry: entry[0], reverse=True):
        parts, rows = pool[i]
        if remaining == 1 and not merit[1]:
            return None, len(pool), 0
        if remaining >= 2 and check:
            for part in parts:
                group = part & live
                if group.bit_count() <= 1:
                    continue
                for other, _ in pool:
                    searches += 1
                    if separates(group, other):
                        break
                else:
                    break
            else:
                return [list(r) for r in rows], len(pool), searches
            continue
        return [list(r) for r in rows], len(pool), 0
    raise ValueError("no separating continuation")
