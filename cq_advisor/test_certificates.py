"""Small independent oracles for the three different cost guarantees."""

from fractions import Fraction
from functools import cache
from itertools import combinations, permutations, product
import unittest

from . import configure, quota, recover


def split(rows, index):
    return {v: tuple(r for r in rows if r[index] == v) for v in {r[index] for r in rows}}


class TestCertificates(unittest.TestCase):
    def test_quota_favorable_paths(self):
        # Exhaust every count of two outlets, including partially filled blocks.
        sizes = [1, 2, 2]
        outlets = [
            dict(name="east", blocks=[dict(units=1), dict(units=2, previous=2)]),
            dict(name="west", blocks=[dict(units=2)]),
        ]
        rows = tuple(product(*(range(n + 1) for n in sizes)))
        goals = dict(
            any_met=any, all_met=all,
            none_met=lambda x: not any(x), any_missed=lambda x: not all(x),
        )

        for goal, predicate in goals.items():
            for target in range(1, 5):
                truth = {
                    r: predicate([r[0] + r[1] >= target, r[2] >= target])
                    for r in rows
                }

                @cache
                def least(live):
                    if len({truth[r] for r in live}) == 1:
                        return 0
                    return min(
                        size + least(branch)
                        for i, size in enumerate(sizes)
                        for branch in split(live, i).values()
                        if branch != live
                    )

                def replay(live, history, paid):
                    out = quota.recommend("q", 1, goal, target, outlets, budget, history)
                    self.assertEqual(out["spent"], paid)
                    self.assertEqual(out["remaining"], budget - paid)
                    self.assertEqual(out["minimum"], least(live))
                    if not least(live):
                        self.assertEqual(out["mode"], "inactive")
                        self.assertIs(out["answer"], truth[live[0]])
                    elif least(live) > budget - paid:
                        self.assertEqual(out["mode"], "unresolved")
                        self.assertIsNone(out["answer"])
                    else:
                        self.assertEqual(out["mode"], "experiment")
                        i = [(0, 0), (0, 1), (1, 0)].index((out["outlet"], out["block"]))
                        self.assertEqual(out["charge"], sizes[i])
                        children = split(live, i)
                        self.assertEqual(out["after_zero_minimum"], least(children[0]))
                        full = least(children[sizes[i]])
                        self.assertEqual(out["after_full_minimum"], full)
                        self.assertLessEqual(
                            paid + sizes[i] + min(map(least, children.values())), budget
                        )
                        for count, branch in children.items():
                            event = dict(
                                source="q", revision=1, reference=str(i), sales=count,
                                outlet=out["outlet"], block=out["block"], pin=out["pin"],
                            )
                            replay(branch, history + [event], paid + sizes[i])

                for budget in range(sum(sizes) + 1):
                    replay(rows, [], 0)

    def test_recover_all_partial_scans(self):
        prices = [5, 2, 7]
        chances = [900, 200, 500]
        goals = ("answer", "winner", "trace", "cost")
        for order in permutations(range(3)):
            truth = {}
            for row in product((False, True), repeat=3):
                trace = []
                for i in order:
                    trace.append([i, row[i]])
                    if row[i]:
                        break
                truth[row] = dict(
                    answer=any(row), winner=i if row[i] else None, trace=trace,
                    cost=sum(prices[j] for j, _ in trace),
                )

            @cache
            def optimum(live, goal):
                # Search every adaptive strategy for the smallest worst charge,
                # then the smallest expectation among those strategies.
                if all(truth[r][goal] == truth[live[0]][goal] for r in live):
                    return 0, Fraction(0), set()
                options = {}
                for i, price in enumerate(prices):
                    branches = split(live, i)
                    if len(branches) > 1:
                        a, b = [optimum(branches[bit], goal) for bit in (False, True)]
                        p = Fraction(chances[i], 1000)
                        options[i] = (
                            price + max(a[0], b[0]),
                            price + (1 - p) * a[1] + p * b[1],
                        )
                best = min(options.values())
                return *best, {i for i in options if options[i] == best}

            for prior in product((None, False, True), repeat=3):
                receipts = [
                    dict(source="r", revision=1, reference=str(i), sensor=i, bit=bit)
                    for i, bit in enumerate(prior) if bit is not None
                ]
                live = tuple(
                    r for r in truth
                    if all(bit is None or bit == r[i] for i, bit in enumerate(prior))
                )
                for goal in goals:
                    worst, mean, choices = optimum(live, goal)
                    q = dict(
                        source="r", revision=1, prices=prices, order=list(order),
                        receipts=receipts, goal=goal, probabilities=chances,
                    )
                    out = recover.advise(**q, budget=worst)
                    self.assertEqual(out["min_new_cost"], worst)
                    self.assertEqual(Fraction(out["expected_new_cost"]), mean)
                    self.assertEqual(out["resolved"][goal], worst == 0)
                    if not worst:
                        self.assertEqual(out["result"][goal], truth[live[0]][goal])
                        self.assertEqual(out["mode"], "inactive")
                    else:
                        self.assertEqual(out["mode"], "experiment")
                        self.assertIn(out["probe"], choices)
                        self.assertEqual(out["charge"], prices[out["probe"]])
                        short = recover.advise(**q, budget=worst - 1)
                        self.assertEqual(short["mode"], "unresolved")
                        self.assertIsNone(short["probe"])

    def test_configure_minimax_trees(self):
        def match(bits, mask):
            return all(m in (b, "-") for b, m in zip(bits, mask, strict=True))

        def menu(spec):
            return {
                bits: spec["fee"] + sum(v for b, v in zip(bits, spec["on"]) if b == "1")
                for bits in ("00", "01", "10", "11") if match(bits, spec["fixed"])
            }

        patterns = ["".join(p) for p in product("-01", repeat=2)]
        for trio in combinations(patterns, 3):
            rules = {k: [p] for k, p in zip("abc", trio, strict=True)}
            objectives = ("identify", "minimum", "satisfy")
            for objective, fixed in product(objectives, ("--", "0-")):
                test = dict(fee=1, fixed=fixed, on=[2, 1])
                deliver = dict(fee=0, fixed="--", on=[8, 3])
                q = dict(rules=rules, objective=objective, test=test, deliver=deliver)
                fees, prices = menu(test), menu(deliver)
                accepted = {
                    k: {b for b in prices if match(b, p)} for k, (p,) in rules.items()
                }
                if objective == "minimum":
                    for k, bits in accepted.items():
                        low = min(prices[b] for b in bits)
                        accepted[k] = {b for b in bits if prices[b] == low}

                def trees(live):
                    # Enumerate every useful tree, including costlier short children.
                    if objective == "identify":
                        if len(live) == 1:
                            yield 0, 0, live[0]
                    else:
                        for b in set.intersection(*(accepted[k] for k in live)):
                            yield prices[b], 0, b
                    for b, fee in fees.items():
                        yes = [k for k in live if match(b, rules[k][0])]
                        no = [k for k in live if k not in yes]
                        if yes and no:
                            for a, c in product(trees(yes), trees(no)):
                                yield fee + max(a[0], c[0]), 1 + max(a[1], c[1]), b

                best = min(trees(list(rules)), default=None)
                if best is None:
                    out = configure.configure(**q, budget=100)
                    self.assertEqual(out["reason"], "no_guaranteed_solution")
                    continue
                cost, depth, _ = best
                out = configure.configure(**q, budget=cost)
                self.assertEqual((out["cost"], out["probes"], out["action"]), best)
                if cost:
                    short = configure.configure(**q, budget=cost - 1)
                    self.assertEqual(short["reason"], "budget")
                    self.assertEqual(short["shortfall"], 1)
                if depth:
                    for value in (0, 1):
                        event = dict(
                            pin=out["pin"], action=out["action"], value=value, source="r",
                        )
                        child = configure.configure(**q, budget=cost, history=[event])
                        self.assertIn(child["mode"], ("decide", "experiment"))
                        self.assertEqual(child["spent"], fees[out["action"]])
                        self.assertLessEqual(child["spent"] + child["cost"], cost)
                        self.assertLess(child["probes"], depth)
                        with self.assertRaises(ValueError):
                            configure.configure(**q, budget=cost + 1, history=[event])
