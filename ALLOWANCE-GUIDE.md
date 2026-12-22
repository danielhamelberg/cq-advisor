# How much could the next check cost?

Use `allowance` for repeated checks where the only answer is whether **every** named item passes. A negative answer means at least one failed. Within each group, every item must have a fixed, independent-of-the-query status. Outcomes may be correlated. A service that gives a full diagnostic report for comparable cost is preferable. This command never contacts a service or authorizes spending.

## Try a reversal

In the extracted ZIP with PowerShell 7 and Python 3.12, run the mock below. Every item in the first two groups passes. Every later item fails.

```powershell
$q = Get-Content -Raw -LiteralPath .\guard74\example.json | ConvertFrom-Json
do {
    $reply = ($q | ConvertTo-Json -Depth 20 -Compress) | py -3.12 -B -m cq_advisor allowance | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Invalid request' }
    if ($reply.mode -ne 'ask') { break }
    $result = if ($reply.next.group -le 2) { 'pass' } else { 'fail' }
    $reply.next | Add-Member -NotePropertyName result -NotePropertyValue $result
    $q.history += $reply.next
} while ($true)
$reply | Select-Object mode,spent,individual,limit,saved_to_date
```

Expect `done`, 119 spent, 108 for individual checks, limit 124 and savings of −11. This is a losing case within the allowance. Group bills are 27, 27, 38 and 27. Substituting pass for every answer costs 76. The last group is where the same opening leads to different next steps.

## Try a smaller allowance

Reload the example, set `$q.allowance = 10` and use `$result = 'pass'` in the loop. The first two groups cost 54. Group three has a ceiling of 91 and a remaining allowance for that group of 37. The whole-group plan can cost 38. The pair plan fits at 37, so the advisor can check the pair first. Four passing groups now cost 84 in total. If the last two groups fail instead, the bill reaches the full limit of 118.

For new jobs, the advisor filters strategies by the actual allowance before choosing among them. An existing 0.30.0 history continues under its original selection rule and final budget check. Its example with allowance 10 and all passes costs 108. Preserve the first contract and all receipts when continuing a job. Avoid combining versions within a history.

## Real inputs

Start with [the example](guard74/example.json). Replace the mock replies with authorized, independently recorded evidence. Keep only the stated fields. The CLI accepts one UTF-8 JSON object at a time, at most 2,000,000 bytes.

- Use a new `scope` per frozen job. Labels begin with a letter or digit and use at most 48 ASCII letters, digits, underscores, dots or hyphens. Set `current` and `reviewed` to true only after checking the scope and service. A false value returns review. Set `full_report` true on a fresh request to skip this method when the better service is available.
- Supply 1 to 64 disjoint `groups` of three. Each entry has a unique `id` even ignoring case and a unique lowercase `digest` of 64 hex digits binding the item, rules and service snapshot. Example digests are placeholders. `estimate` is an integer pass percentage from 1 to 99. `floor` is an integer from zero through the estimate. Use zero without a defensible lower bound.
- `unit` is an integer from 0 to 64 per item appearance. Every check costs 8 plus this amount for **each** item named, including repeats. `allowance` is the maximum cumulative excess over individual checks, 0 to 16. For each arriving group, spent plus the worst remaining branch of that group must fit its `prefix_limit`. The advisor reserves individual checks for all subsequent groups. It vetoes unaffordable plans. An allowance of zero may preclude learning entirely.
- Begin with `history` equal to an empty list. On `ask`, check the returned IDs together. Append an exact copy of `next` with the single extra field `result`, using `pass`, `fail` or `unavailable`. Resubmit the entire object. A missing reply is charged and returns `review`. Stop on any mismatch. `done` means the answers determine the statuses under the stated assumptions.

## Pick a rule before starting

| Rule | Selection |
|---|---|
| recent | After two individual groups, choose by cost over the previous four complete groups. Consider individual, whole group, pair and two plans with four or five checks allowed. |
| all | Same menu, using all completed groups. |
| three, two | As recent, using only the first three or two choices in that menu. |
| simple | Try the whole group if feasible unless the last four completed groups show no net savings from doing so. |
| unlocked, protect | After two individual groups, test for prior savings on the five-check plan. Consider the five- then four-check plan. Protect also reserves half the highest prior savings. |
| individual | One item per check. |

Earlier complete statuses let the advisor reconstruct past alternative bills without new requests. The best window varies with ordering. The cap covers only stated service charges. It excludes CPU, time, verification of the service and anything paid outside this history. A stateless replay can detect incompatible receipts. It cannot authenticate evidence, prevent a rewrite or enforce a real budget. Hold the original manifest, external evidence, payment ledger and latest receipt independently. Preserve existing approval requirements. [Quickstart](QUICKSTART.md).
