# Repair one link without displacing an existing success

Use `swap` when a complete one-to-one mapping is known to exist and a reliable service can verify a proposed pair. An example is a roster of unique items whose identifiers were separated from their names. Prefer the full registry when available. Skip this procedure for ambiguous, missing, repeated or changing targets.

Suppose the current assignment contains A to X and B to Y. An independent check confirms A to Y. Both former links must have been wrong. Swap only the targets of A and B in the proposal. A to Y is confirmed. B to X remains provisional. **One false positive can destroy two correct links.** The advisor never changes a source, invokes a verifier or issues approval.

## Try three rows

In the extracted ZIP with PowerShell 7 and Python 3.12, run this demonstration with simulated answers.

```powershell
$q = Get-Content -Raw -LiteralPath .\switch74\example.json | ConvertFrom-Json
do {
    $reply = ($q | ConvertTo-Json -Depth 20 -Compress) | py -3.12 -B -m cq_advisor swap | ConvertFrom-Json
    if ($LASTEXITCODE -ne 0) { throw 'Invalid request' }
    if ($reply.mode -ne 'ask') { break }
    $result = 'pass'
    $reply.next | Add-Member -NotePropertyName result -NotePropertyValue $result
    $q.history += $reply.next
} while ($true)
$reply | Select-Object mode,spent,confirmed,unconfirmed,exchanges,links
```

The first two checks confirm a to Y and b to Z, costing 18. The third nomination is already held, so c to X is left provisional. Inspect `$reply.links`. Only direct positive receipts are labeled confirmed, even when other facts might force a result.

## Save checks that cannot succeed

Suppose a, b and c initially hold X, Y and Z. Offer a to Y, a to Z, b to X, c to X and b to Z in that order. If the first two checks fail, a must hold X under the stated assumptions. With nine units left, `swap` skips both offers for X and asks about b to Z. The proposal still marks a to X as provisional.

The advisor skips a pair only when no complete one-to-one assignment can include it given the earlier receipts, or when one of the ordinary skip rules below applies. It counts these additional omissions in `omitted.impossible` when positive. A pair that must succeed still needs a direct check before a swap. If an earlier version already charged for a logically impossible pair, include that receipt. The replay still charges it and flags any contradictory pass. Legacy charges must form a prefix. Once an impossible pair has been skipped under the new rule, later impossible pairs cannot be billed as legacy checks.

## Real inputs

Start with [the example](switch74/example.json). Supply only the given fields. The CLI reads a single UTF-8 JSON object of at most 2,000,000 bytes.

- Give the job a stable `scope`. Set `current`, `reviewed` and `bijective` to true only if independently warranted. Otherwise the command requests review. Set `full_report` true for a fresh job to skip the process when the registry is available.
- `items` contains 1 to 512 rows. The initial mapping has unique `id` values and unique `target` values, ignoring case within each column. Scope, row and target labels start with an alphanumeric character and contain up to 48 ASCII letters, digits, dots, underscores or hyphens. Each unique lowercase 64-hex-digit `digest` must bind that row, assignment and verifier snapshot. Replace the dummy example values.
- `offers` contains up to 4,096 pairs of existing row and target labels in priority order, matching case. Exact repeats, pairs already held at inspection, and conflicts with confirmed pairs are skipped. The order can change the result. `budget` is an integer from 0 to 36,864. Every attempted check costs nine units.
- Start with empty `history`. On `ask`, independently check only the named pair. Append an exact copy of `next` with the extra field `result` equal to `pass`, `fail` or `unavailable`. Return the complete request with this history. A negative leaves the proposal unchanged. An unavailable answer consumes the fee and stops for review. Contradictory evidence that admits no bijection also stops for review.
- `done` means the offers or budget ran out. Examine `unconfirmed`, `rejected_in_assignment` and the status of each link. A displaced row may receive a previously rejected target. Never apply that link. Retain the original mapping for rollback and resolve all outstanding rows independently.

This is stateless advice. A consistent story can still be false. Keep the approved manifest, receipts, latest digest and expenditures outside the tool. A digest does not establish provenance or prevent replay of a shorter history. Stop on any mismatch. Preserve operator approvals and existing audit boundaries. [Quickstart](QUICKSTART.md).
