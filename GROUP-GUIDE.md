# Which candidates should I check together?

Use `group` only when a reliable service answers one question for a fixed price. **Does every item in this subset pass?** A positive answer covers all of them. A negative answer says at least one failed. The command chooses a subset to check and uses your answers to narrow the remaining possibilities. The operator retains the evidence, approvals and budget.

**Get a full report first if it provides the same evidence at the same or lower cost.** With cheap individual tests, planner overhead alone can exceed the savings. This command is useful to investigate a genuine limit on what each request can reveal.

**Keep the original contract and complete history.** Batches started in 0.30.0 replay under their original selection rule. Fresh batches of four to six items use a new contract identifier. Finish 0.29.0 batches with that earlier release. Reconcile the external ledger before starting any new batch.

## Try a two-item example

Extract the complete Advisor ZIP into a new directory. From that directory run the following PowerShell 7 example with Python 3.12. It uses two fictitious results. No service is contacted.

```powershell
$q = Get-Content -Raw batch73/example.json | ConvertFrom-Json
function Get-GroupAdvice($request) {
    $reply = $request | ConvertTo-Json -Depth 20 -Compress | py -3.12 -B -m cq_advisor group
    if ($LASTEXITCODE) { throw "Review request and check log" }
    $reply | ConvertFrom-Json
}
$a = Get-GroupAdvice $q
$a.next.ids
$event = $a.next
$event | Add-Member -NotePropertyName result -NotePropertyValue fail
$q.history = @($event)
$b = Get-GroupAdvice $q
$b.next.ids
$event = $b.next
$event | Add-Member -NotePropertyName result -NotePropertyValue pass
$q.history += $event
$c = Get-GroupAdvice $q
$c | Select-Object mode, spent, established_pass, established_fail
```

The example first checks **parser and report** together. The simulated failure leaves both unresolved. Check **report** next. Its pass proves the parser failed. The command finishes with two charges. If the second test had failed, the parser would still need a separate check. An initial pass would finish after one charge.

The parser has a high estimated chance of passing, but weaker evidence behind that estimate. Checking the report second gives a worst expected count of 1.9 against the declared lower bounds. Checking the parser second would give 2.5. Individual checks cost exactly two. This illustration uses invented percentages and digests.

## Prepare a request

Start from [the example](batch73/example.json). Supply one JSON object on standard input, at most 65,536 bytes, with no duplicate or extra fields. Keep source text, customer information and credentials out.

| Field | What you supply |
| --- | --- |
| `scope` | A new opaque label for the immutable snapshot, reviewer, rule and budget. Use a unique label if any of them change. |
| `current`, `reviewed` | Booleans. Confirm freshness, fixed fees, matching pass criteria, available authority and reviewed inputs separately. Leave false when unsure. |
| `full_report` | True at the start if an equivalent, affordable full report is available. The response is `skip`. |
| `items` | One to six distinct candidates in fixed order. Each has a unique `id` ignoring case and a unique `digest` of the fixed proposal and check context, in 64 lowercase SHA-256 hex characters. Scope and IDs start with an ASCII letter or digit and use at most 64 letters, digits, dots, underscores or hyphens. |
| `estimate`, `floor` | Per item, integer percentages. Estimate from 1 to 99. Floor from 0 to the estimate. Use zero unless a lower bound is defensible for this population. Past accuracy alone gives no such guarantee. |
| `limit` | Total number of checks available for the batch, between zero and the item count plus two. Below the item count, resolving every possible outcome cannot be guaranteed. |
| `history` | Start with an empty list. After an approved check, copy the complete `next` object and add only `result`, one of `pass`, `fail` or `unavailable`. Append the object in order. Resubmit the entire request. |

## Read the advice

- **ask** proposes exactly one subset at a fee of one. Submit only the exact frozen items in `next.ids` through the approved channel. An individual plan means grouping offered no strict improvement under the stated assumptions.
- **done** means the supplied bits force all statuses. `established_pass`, `established_fail` and `unresolved` are logical consequences of those bits. Preserve the actual receipts and apply the existing audit rules.
- **review** stops on stale or unreviewed inputs, insufficient budget, or unavailable evidence. A failed service, timeout, malformed reply or changed rule is never a negative test. An `unavailable` attempt consumes one charge and stops this plan. Reconcile actual spending externally. Invalid requests or mismatched histories return a review response and exit code 2.
- **skip** leaves the full report to the operator. Every decision is advisory. No action, spending, audit result or approval is issued by the command.

## Costs and limits

`plan.expected` is the starting expected number of checks under independent estimates. `plan.upper` is the maximum expectation under any dependence satisfying the supplied lower bounds. Both are exact fractions for the **whole initial plan**, including work already done. `plan.depth` is the maximum number of checks on any path. Only the depth is an unconditional call cap under the fixed service assumptions. Use `spent` and `remaining` to track the submitted history. Costs exclude planning time, service latency and any fee per item.

For two or three items the advisor compares a table covering every attainable best cost for deterministic questions. It first minimizes the worst expected number of checks. It prefers individual checks on a tie with that method. Otherwise it breaks ties by nominal mean and then maximum depth. For four to six items the advisor tries partitions with parts of at most five items. The `mixed` candidate can combine trees based on estimates, trees based on floors and exact two- and three-item solutions within one batch. The planner ranks the complete alternatives by worst expected cost, then nominal mean, then depth. A better expected cost can require a longer worst-case path within the original limit. The search can still miss a better plan for larger batches.

Each part lists zero-based item indices. In its cost table, bit zero of a row number marks the first listed item as passing, bit one the next, and so on. The certificate gives a distribution of row numbers attaining the bound and a matching upper bound from an offset plus a penalty for each failed item.

The command is stateless across invocations. It checks consistency of the supplied history. Chained hashes cannot authenticate service answers or detect a caller deleting the end of the log. Keep a separate trusted record of the latest receipt and spend. A dishonest or changing service can yield false conclusions. Stop on any discrepancy. To roll back, stop using `group` and use individual checks within the actual remaining budget, or use the previous portable release. No changes to installed CQ are required.
