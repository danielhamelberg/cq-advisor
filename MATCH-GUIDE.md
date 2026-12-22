# Which link is worth verifying?

Use `match` when you have a small one-to-one mapping, competing explanations and a price for verifying a single link. If the undamaged source is available, look up all the links directly. If several rows can share the same label, this model does not apply.

## Try it locally

From the extracted CQ Advisor folder in PowerShell, run

```powershell
Get-Content -Raw links69/example.json | py -3.11 -B -m cq_advisor match
```

The example has four rows. Three can still change. Checking `line` costs one point. Under the supplied weights this increases expected utility by 80/9 points before fees and 71/9 after fees. If the answer is `total`, the proposal for `sum` changes to `quantity`. If it is `count`, the proposal for `unit` changes to `quantity`. A third outcome leaves the proposal unchanged. Checking the already determined `amount` has no value.

To exercise that first branch with a **simulated** answer, run

```powershell
$q = Get-Content -Raw links69/example.json | ConvertFrom-Json
$r = $q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor match | ConvertFrom-Json
$q.history = @(@{ id = 'line'; state = 'verified'; label = 'total'; fee = 1; contract = $r.contract })
$q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor match
```

The result stops with one point spent and two remaining. All four links now follow from the constraints and that observation. No external tool runs and no database changes.

## Prepare a request

* Give the job a stable `scope` and an integer `budget` from zero to ten million. Keep scope, prices, budget, row order, label order, values and weights fixed for a replay. Use unique identifiers of up to 48 letters, digits, periods, underscores or hyphens starting with an ASCII letter or digit.
* Supply one to ten unique `labels` and the same number of `rows`. Each row has an `id`, a `value` for getting it right, a `price` for checking it and a `weights` object over its compatible labels. Values, prices and weights are integers from one to one million. Use the same units for utility and price. Omission rules out a link completely. Include every plausible link. Merge aliases before assigning weights.
* Set `current` and `reviewed` to true only after checking the data, utilities and one-to-one constraint. Use an empty `history` for a new job. On replay include every paid check once. Use `verified` only for an externally verified label. Use `expired` without a label for an unavailable result. The price remains spent. Neither state allows buying the same row again. A contract binds the inputs and cannot authenticate the claim, establish freshness or detect omitted receipts.
* A result of `review` means the request is malformed, stale, inconsistent, unreviewed or over budget. Recover the actual evidence and cost record before continuing. A result of `stop` can mean uncertainty remains with no affordable positive check. Read the reason. A result of `check` recommends a question only. No output certifies correctness or grants authority to execute.

## Interpret the numbers

The assumed probability of a complete mapping is proportional to the product of its link weights. The proposed mapping maximizes the sum of the values of its correct links in expectation. Each check partitions the possible mappings by the label an operator could actually observe. Every return has a conditional proposal and shows which other links change. The calculation uses exact fractions. It assumes an accurate observation and mandatory consistency with it. An expired check can cost money without helping. If expiry is likely, assess it separately before spending.

The advisor considers one more check at a time. It selects only strictly positive expected net value. Equal net values favor lower price and then input row order. Tied mappings favor earlier labels in row order. A tie can change the displayed proposal. The `forced` list depends on the allowed links and observations alone. A high estimated weight does not make a link forced.

When the previous proposal becomes infeasible, honoring a check can displace several more valuable correct links. The calculator reports negative changes in that case. Its scores depend on the supplied weights, utilities and constraint model. It does not learn those weights, judge their accuracy or optimize a whole sequence. Use it for explicit what-if comparisons only. Keep an unmodified fallback and confirm critical links against a trusted source.
