"""Exact worst relative loss with independently variable rows. Earlier plans win ties."""


def require(condition):
    if not condition:
        raise ValueError("invalid decision table")


def validate(table):
    require(type(table) is list and 1 <= len(table) <= 64)
    require(all(type(row) is list and 1 <= len(row) <= 8 for row in table))
    require(type(table[0][0]) is list)
    n = len(table[0][0])
    require(1 <= n <= 64)
    for row in table:
        for v in row:
            require(
                type(v) is list
                and len(v) == n
                and all(type(x) is int and abs(x) <= 10**9 for x in v)
            )
    return n


def scores(table, state):
    require(len(state) == len(table))
    selected = [row[j] for row, j in zip(table, state, strict=True)]
    return [sum(col) for col in zip(*selected, strict=True)]


def best(totals):
    return totals.index(max(totals))


def compare(table, incumbent):
    n = validate(table)
    require(type(incumbent) is int and 0 <= incumbent < n)
    margins = []
    states = []
    for j in range(n):
        diffs = [[v[j] - v[incumbent] for v in row] for row in table]
        states.append([best(d) for d in diffs])
        margins.append(sum(max(d) for d in diffs))
    rival = best(margins)
    gap = margins[rival]
    stable = gap == 0 and rival == incumbent
    witness = None
    if not stable:
        witness = states[rival]
        totals = scores(table, witness)
        require(best(totals) != incumbent and totals[rival] - totals[incumbent] == gap)
    return dict(
        plan=incumbent,
        regret=gap,
        stable=stable,
        rival=rival,
        witness=witness,
        margins=margins,
    )


def interval(table, incumbent):
    n = validate(table)
    lower = sum(min(v[incumbent] for v in row) for row in table)
    return all(
        lower >= sum(max(v[j] for v in row) for row in table) + int(j < incumbent)
        for j in range(n)
        if j != incumbent
    )


def robust(table):
    n = validate(table)
    matrix = [[0] * n for _ in range(n)]
    for row in table:
        # Keep each row's two alternatives together, including shared effects.
        for i in range(n):
            col = matrix[i]
            if len(row) == 1 or len(row) == 2 and row[0] == row[1]:
                a = row[0]
                for j in range(n):
                    col[j] += a[j] - a[i]
            elif len(row) == 2:
                a, b = row
                for j in range(n):
                    col[j] += max(a[j] - a[i], b[j] - b[i])
            else:
                for j in range(n):
                    col[j] += max(a[j] - a[i] for a in row)
    losses = list(map(max, matrix))
    k = losses.index(min(losses))
    return dict(
        plan=k,
        regret=losses[k],
        stable=losses[k] == 0 and best(matrix[k]) == k,
        losses=losses,
    )


def candidate(table, i, v):
    return table[:i] + [[v]] + table[i + 1 :]


def measurement(table, weights):
    require(
        len(weights) == len(table) and all(type(n) is int and n > 0 for n in weights)
    )
    base = robust(table)
    if base["stable"]:
        return dict(index=None, base=base, choices=[])
    choices = []
    for i, opts in enumerate(table):
        if all(x == opts[0] for x in opts):
            continue
        require(len(opts) == 2)
        results = [robust(candidate(table, i, v)) for v in opts]
        losses = [r["regret"] for r in results]
        order = [
            sum(losses),
            max(losses),
            sum(not r["stable"] for r in results),
            -weights[i],
            i,
        ]
        choices.append(dict(index=i, order=order, regrets=losses))
    require(choices)
    return dict(
        index=min(choices, key=lambda c: c["order"])["index"],
        base=base,
        choices=choices,
    )
