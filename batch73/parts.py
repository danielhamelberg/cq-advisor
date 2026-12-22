"""Choose a fixed partition and spend each spare check at most once."""

from dataclasses import dataclass, replace
from fractions import Fraction as Q
from functools import lru_cache

from .engine import members, subsets
from .exact import Exact, require
from .risk import worst, verify, independent
from small73.plan import select as compact


@dataclass(frozen=True)
class Component:
    size: int
    cap: int
    expected: Q
    bound: Q
    depth: int
    states: dict
    costs: tuple
    proof: dict


@lru_cache(maxsize=1024)
def design(p, cap):
    tree = Exact(p, cap)
    states = {}
    costs = []
    for v in range(1 << len(p)):
        prefix = ()
        trace = tree.run(lambda mask: v & mask == mask)
        for mask, bit in trace["events"]:
            require(states.setdefault(prefix, (mask, None)) == (mask, None))
            prefix += (bit,)
        require(prefix not in states and trace["solved"] == v)
        states[prefix] = (None, v)
        costs.append(len(prefix))
    require(max(costs) <= cap and independent(costs, p) == tree.expected)
    return states, tuple(costs), tree.expected


@lru_cache(maxsize=2048)
def part(p, floors, cap):
    states, costs, expected = design(p, cap)
    proof = worst(costs, floors)
    bound = verify(costs, floors, proof)
    return Component(len(p), cap, expected, bound, max(costs), states, costs, proof)


@lru_cache(maxsize=2048)
def compact_part(p, floors, cap):
    """Keep the exact two- and three-item solutions available inside larger batches."""
    require(len(p) in (2, 3))
    tree, policy = compact(p, floors, cap)
    states = {}

    def visit(node, path):
        if type(node) is int:
            states[path] = (None, node)
            return
        mask, no, yes = node
        states[path] = (mask, None)
        visit(no, path + (False,))
        visit(yes, path + (True,))

    visit(tree.tree, ())
    item = policy["parts"][0]
    return Component(
        len(p), cap, Q(policy["expected"]), tree.bound, policy["depth"], states,
        tuple(item["costs"]), item["certificate"],
    )


def remap(mask, indices):
    return sum(1 << i for j, i in enumerate(indices) if mask & (1 << j))


class Portfolio:
    def __init__(self, probabilities, floors, limit, *, mixed=False):
        p = tuple(map(Q, probabilities))
        f = tuple(map(Q, floors))
        n = len(p)
        require(
            1 <= n <= 6 and len(f) == n and type(limit) is int and n <= limit <= n + 2
        )
        require(all(0 <= a <= b < 1 and b > 0 for a, b in zip(f, p, strict=True)))
        self.limit = limit
        self.n = n
        self.full = (1 << n) - 1

        @lru_cache(None)
        def choices(mask):
            ids = members(mask)
            k = len(ids)
            if k > 5:
                return ()
            if k > 1 and (limit == n or not any(f[i] for i in ids)):
                return ()
            a = tuple(p[i] for i in ids)
            b = tuple(f[i] for i in ids)
            if k == 1:
                return (part(a, b, 1),)
            # With k checks and 2**k possible worlds every test is a singleton.
            options = []
            for cap in range(k + 1, min((1 << k) - 1, k + limit - n) + 1):
                candidates = [part(a, b, cap)]
                if mixed:
                    # Different parts may benefit from different forecasts.
                    # Compare all candidates under the original probabilities.
                    alt = tuple(max(x, Q(1, 1000)) for x in b)
                    if a != alt:
                        c = part(alt, b, cap)
                        candidates.append(replace(c, expected=independent(c.costs, a)))
                    if k <= 3 and all((v * 100).denominator == 1 for v in a + b):
                        candidates.append(compact_part(a, b, cap))
                options.extend(c for c in candidates if c.bound <= k)
            return tuple(options)

        @lru_cache(None)
        def optimize(mask, spare):
            if not mask:
                return (Q(0), Q(0), 0, ())
            scores = []
            for group in subsets(mask):
                if not group & (mask & -mask):
                    continue
                for index, c in enumerate(choices(group)):
                    used = c.depth - c.size
                    if used <= spare:
                        w, m, h, tail = optimize(mask ^ group, spare - used)
                        scores.append(
                            (
                                c.bound + w,
                                c.expected + m,
                                c.depth + h,
                                ((group, index),) + tail,
                            )
                        )
            return min(scores)

        self.bound, self.expected, self.depth, parts = optimize(self.full, limit - n)
        if self.bound == n:
            self.expected = Q(n)
            self.depth = n
            parts = tuple((1 << j, 0) for j in range(n))
        self.parts = [
            (tuple(members(group)), choices(group)[index]) for group, index in parts
        ]
        require(self.bound <= n and self.depth <= limit)
        optimize.cache_clear()
        choices.cache_clear()

    def status(self, events):
        pos = 0
        yes = no = 0
        for ids, c in self.parts:
            path = ()
            while True:
                q, v = c.states[path]
                if q is None:
                    yes |= remap(v, ids)
                    no |= remap(((1 << len(ids)) - 1) ^ v, ids)
                    break
                query = remap(q, ids)
                if pos == len(events):
                    return query, yes, no
                m, reply = events[pos]
                require(type(m) is int and m == query and type(reply) is bool)
                pos += 1
                path += (reply,)
        require(len(events) == pos and yes | no == self.full and not yes & no)
        return 0, yes, no

    def run(self, check):
        events = []
        while True:
            q, yes, _ = self.status(events)
            if not q:
                return dict(solved=yes, events=events, forecast=str(self.expected))
            bit = check(q)
            require(type(bit) is bool and len(events) < self.limit)
            events.append([q, bit])

    def summary(self):
        return dict(
            expected=str(self.expected),
            upper=str(self.bound),
            depth=self.depth,
            parts=[
                dict(
                    indices=list(ids),
                    depth=c.depth,
                    costs=list(c.costs),
                    certificate=c.proof,
                )
                for ids, c in self.parts
            ],
        )


def clear():
    design.cache_clear()
    part.cache_clear()
    compact_part.cache_clear()
