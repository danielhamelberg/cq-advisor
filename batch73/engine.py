"""Exact expected check counts for nested tests of independent guesses."""

from functools import lru_cache
from fractions import Fraction


def members(mask):
    return [i for i in range(mask.bit_length()) if mask & (1 << i)]


def subsets(mask):
    m = mask
    while m:
        yield m
        m = (m - 1) & mask


class Plan:
    def __init__(self, probabilities, mode="nested"):
        if not 1 <= len(probabilities) <= 8 or mode not in (
            "nested",
            "individual",
            "whole",
            "halves",
            "uniform",
        ):
            raise ValueError("invalid mode or count")
        p = tuple(map(Fraction, probabilities))
        if not all(0 < v < 1 for v in p):
            raise ValueError("interior probabilities required")
        self.all = (1 << len(p)) - 1
        self.mode = mode
        if mode == "uniform":
            p = (Fraction(4, 5),) * len(p)
        self.weights = p

        @lru_cache(None)
        def mass(mask):
            if not mask:
                return Fraction(1)
            bit = mask & -mask
            return p[bit.bit_length() - 1] * mass(mask ^ bit)

        @lru_cache(None)
        def plan(mask, failed):
            if not mask or (failed and mask.bit_count() == 1):
                return Fraction(0), 0
            choices = subsets(mask)
            if mode == "individual" or (
                mode == "whole" and (failed or mask != self.all)
            ):
                choices = [mask & -mask]
            if (
                mode in ("halves", "whole")
                and not failed
                and (mode == "halves" or mask == self.all)
            ):
                choices = [mask]
            if mode == "halves" and failed:
                choices = [sum(1 << i for i in members(mask)[: mask.bit_count() // 2])]
            best = None
            for a in choices:
                if failed and a == mask:
                    continue
                b = mask ^ a
                # F is the expected continuation multiplied by P(at least one error).
                if failed:
                    cost = (
                        1
                        - mass(mask)
                        + plan(a, True)[0]
                        + (1 - mass(a)) * plan(b, False)[0]
                        + mass(a) * plan(b, True)[0]
                    )
                else:
                    cost = 1 + plan(a, True)[0] + plan(b, False)[0]
                key = (cost, a.bit_count(), a)
                if best is None or key < best:
                    best = key
            return best[0], best[2]

        self.node = plan
        self.expected = plan(self.all, False)[0]

    def run(self, check):
        solved = 0
        transcript = []

        def walk(mask, failed):
            nonlocal solved
            if not mask or (failed and mask.bit_count() == 1):
                return
            a = self.node(mask, failed)[1]
            response = check(a)
            if type(response) is not bool:
                raise ValueError("a reliable pass or fail bit is required")
            transcript.append([a, response])
            if response:
                solved |= a
            else:
                walk(a, True)
            walk(mask ^ a, failed and response)

        walk(self.all, False)
        return dict(solved=solved, events=transcript, forecast=str(self.expected))
