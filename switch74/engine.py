"""Propose the next link to verify without silently changing unrelated links."""


def require(value):
    if not value:
        raise ValueError("invalid one-to-one assignment")


class Feasible:
    """Keep one private matching that satisfies every recorded pass and fail."""

    def __init__(self, picks):
        self.picks = list(picks)
        self.holders = [0] * len(picks)
        for i, j in enumerate(picks):
            self.holders[j] = i
        self.all_targets = (1 << len(picks)) - 1
        self.allowed = [self.all_targets] * len(picks)
        self.valid = True

    def _repair(self, root, choices, commit):
        # Restrict one row. An alternating path must return to its old target.
        # Visit each target at most once, even on a dense 512-row job.
        old = self.picks[root]
        unseen = self.all_targets
        queue = [root]
        parent = {}
        for i in queue:
            options = (choices if i == root else self.allowed[i]) & unseen
            if options & (1 << old):
                if commit:
                    j = old
                    while True:
                        self.holders[j] = i
                        self.picks[i], j = j, self.picks[i]
                        if i == root:
                            break
                        i = parent[i]
                return True
            unseen ^= options
            while options:
                bit = options & -options
                options ^= bit
                row = self.holders[bit.bit_length() - 1]
                parent[row] = i
                queue.append(row)
        return False

    def record(self, i, j, passed):
        self.allowed[i] &= (1 << j) if passed else ~(1 << j)
        self.valid = self.valid and self._repair(i, self.allowed[i], commit=True)

    def supports(self, i, j):
        return self.valid and self._repair(i, self.allowed[i] & (1 << j), commit=False)


def exchange(initial, offers, budget, respond, skip=None):
    n = len(initial)
    require(
        1 <= n <= 512
        and all(type(v) is int for v in initial)
        and sorted(initial) == list(range(n))
    )
    require(type(budget) is int and budget >= 0 and len(offers) <= 4096)
    require(
        all(type(i) is type(j) is int and 0 <= i < n and 0 <= j < n for i, j in offers)
    )
    choices = list(initial)
    holders = [0] * n
    for i, j in enumerate(choices):
        holders[j] = i
    frozen = set()
    seen = set()
    used = 0
    history = []
    swaps = []
    omitted = dict(duplicate=0, current=0, conflict=0)
    reason = "exhausted"
    target = None
    for i, j in offers:
        if (i, j) in seen:
            omitted["duplicate"] += 1
            continue
        seen.add((i, j))
        if choices[i] == j:
            omitted["current"] += 1
            continue
        other = holders[j]
        if i in frozen or other in frozen:
            omitted["conflict"] += 1
            continue
        if used + 9 > budget:
            reason = "limit"
            break
        if skip is not None and skip(i, j):
            omitted["impossible"] = omitted.get("impossible", 0) + 1
            continue
        result = respond(i, j)
        if result is None:
            reason = "ask"
            target = [i, j]
            break
        require(result in ("pass", "fail", "unavailable"))
        used += 9
        history.append([i, j, result])
        if result == "unavailable":
            reason = "missing_evidence"
            break
        if result == "pass":
            former = choices[i]
            require(i != other and choices[other] == j)
            choices[i], choices[other] = j, former
            holders[j], holders[former] = i, other
            frozen.add(i)
            swaps.append([i, other])
    require(sorted(choices) == list(range(n)) and used == 9 * len(history) <= budget)
    return dict(
        picks=choices,
        history=history,
        swaps=swaps,
        verified_rows=sorted(frozen),
        spent=used,
        remaining=budget - used,
        omitted=omitted,
        reason=reason,
        target=target,
    )
