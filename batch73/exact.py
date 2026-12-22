"""Plan overlapping pass/fail tests with an absolute check limit, up to five items."""

from fractions import Fraction
from functools import lru_cache
from heapq import heapify, heappop, heappush
from math import prod


def require(ok):
    if not ok:
        raise ValueError("invalid or infeasible check")


def build(probabilities):
    """Integer masses. A bit in a state denotes a still-possible vector of correct guesses."""
    probs = tuple(Fraction(p) for p in probabilities)
    n = len(probs)
    require(1 <= n <= 5 and all(0 < p < 1 for p in probs))
    vectors = range(1 << n)
    weights = [
        prod(
            p.numerator if (v >> i) & 1 else p.denominator - p.numerator
            for i, p in enumerate(probs)
        )
        for v in vectors
    ]
    terms = [sum(1 << v for v in vectors if v & test == test) for test in vectors]
    root = terms[0]

    @lru_cache(None)
    def mass(s):
        return sum(w for j, w in enumerate(weights) if s & (1 << j))

    @lru_cache(None)
    def lower(s):
        # Without the allowed-query restriction every binary tree is a code.
        # Combining the two lightest leaves gives its optimum weighted depth.
        q = [w for j, w in enumerate(weights) if s & (1 << j)]
        heapify(q)
        total = 0
        while len(q) > 1:
            val = heappop(q) + heappop(q)
            heappush(q, val)
            total += val
        return total

    def choose(s, limit):
        require(
            type(limit) is int
            and limit >= 0
            and type(s) is int
            and s
            and (s & root) == s
        )
        return solve(s, min(limit, s.bit_count() - 1))

    @lru_cache(None)
    def solve(s, b):
        if not s & (s - 1):
            return 0, 0
        if s.bit_count() > 1 << b:
            return None
        possibilities = []
        tested = set()
        for test in range(1, 1 << n):
            yes = s & terms[test]
            no = s ^ yes
            if not yes or not no or max(yes.bit_count(), no.bit_count()) > 1 << (b - 1):
                continue
            key = min(yes, no)
            if key in tested:
                continue
            tested.add(key)
            possibilities.append(
                (lower(yes) + lower(no), test.bit_count(), test, yes, no)
            )
        best = None
        for bound, _, test, yes, no in sorted(possibilities):
            if best is not None and bound >= best[0]:
                break
            # A cheap infeasibility check on the smaller side before expanding the larger.
            if yes.bit_count() > no.bit_count():
                yes, no = no, yes
            left = choose(yes, b - 1)
            if left is None or (best is not None and left[0] + lower(no) >= best[0]):
                continue
            right = choose(no, b - 1)
            if right is None:
                continue
            if best is None or left[0] + right[0] < best[0]:
                best = left[0] + right[0], test
        if best is None:
            return None
        return mass(s) + best[0], best[1]

    return root, terms, mass, choose


class Exact:
    def __init__(self, probabilities, limit):
        weights = tuple(probabilities)
        self.n = len(weights)
        require(type(limit) is int and self.n <= limit < 1 << self.n and self.n <= 5)
        self.limit = limit
        self.root, self.terms, self.mass, self.choose = build(weights)
        self.expected = Fraction(self.choose(self.root, limit)[0], self.mass(self.root))

    def status(self, events):
        state = self.root
        b = self.limit
        for test, reply in events:
            require(type(test) is int and type(reply) is bool and b > 0)
            require(self.choose(state, b)[1] == test and test > 0)
            yes = state & self.terms[test]
            state = yes if reply else state ^ yes
            b -= 1
        cost, target = self.choose(state, b)
        return dict(
            test=target,
            remaining=b,
            possibilities=state.bit_count(),
            expected=str(Fraction(cost, self.mass(state))),
            solved=None if target else state.bit_length() - 1,
        )

    def run(self, check):
        s = self.root
        events = []
        while s & (s - 1):
            m = self.choose(s, self.limit - len(events))[1]
            response = check(m)
            require(type(response) is bool)
            yes = s & self.terms[m]
            s = yes if response else s ^ yes
            events.append([m, response])
        return dict(
            solved=s.bit_length() - 1, events=events, forecast=str(self.expected)
        )
