# Should I spend a model call?

The `consult` command compares optional calls against keeping a local result. It can rank several batches under a shared call limit. It does not run the model, learn from its own suggestions, verify your records, change the installed audit plugin or grant authority.

## Try it locally

Extract the ZIP into its own folder. From that folder run in PowerShell with Python 3.11 or 3.12. The advisor uses the standard library only.

```powershell
Get-Content -Raw examples/consult.json | py -3.11 -B -m cq_advisor consult
py -3.11 -B -m unittest cq_advisor.test_consult
py -3.11 -B check_package.py
```

The example is synthetic. The host has five batches and room for two calls. The advisor recommends considering `largest` and `urgent`. One batch is already resolved. The two proposed calls have an estimated price of 104 and require a combined reserve of 200. The earlier comparisons cost 48 and advisor overhead costs two more units. A change to `shift_bps` of 10000 tests the extreme assumption that every future opportunity becomes a loss. The result is no call.

## Before you use it

1. Decide what counts as an independently checked improvement. Use the same unit of value for all gains, losses and expenses. A gain is an item the intervention fixed that the local policy missed. A loss is an item the local policy would have gotten right. A correct answer supplied by the existing fallback alone contributes no gain.
2. Count the items the intervention could actually change **before** dispatch. Remove already verified successes that cannot be disturbed, outcomes fixed by constraints, and changes with no remaining path to acceptance. When uncertain, use an honest upper bound and review its comparability to history.
3. Build a complete record of paired, reviewed outcomes from comparable jobs. Include failed, costly and unhelpful calls. Match procedures, model and prompt versions, baseline, available evidence, objective, check limits and evaluator. Keep correlated records in one source. Never split one training source into several to meet a threshold.
4. Inspect the result. If local review is sufficient, use it. If evidence is weak, look for a cheap independent check or a separately authorized experiment. A positive estimate is provisional. The operator owns the decision, tool access, budget, outcome verification and rollback.

## Inputs

Use the example's exact keys. Requests are JSON objects up to 2 MB. Counts and prices are integers. Identifiers use one to 80 lower-case ASCII letters, digits, dots, hyphens or underscores, starting with a letter or digit.

| Key | Meaning |
|---|---|
| version, scope | Integer 1 and a stable ID for the whole comparison contract. Change it when material conditions change |
| reviewed, current, complete | Three booleans. Set true only after reviewing scope, freshness, omitted trials, cost coverage, source grouping and value assumptions |
| unit_value, loss_price | Positive value of a verified new success and positive penalty for displacing a previously correct item |
| shift_bps | Fraction of the future cases to replace by losses, 0 to 10,000 basis points |
| history_share_bps | Fraction of acquisition cost to recover on this decision, 0 to 10,000. Report full historical cost separately even when treating it as sunk |
| overhead | Additional decision cost, including preparation and review as appropriate |
| reserve, budget, max_calls | Positive common worst-case price per call, remaining resources for new calls after setup, and limit on new calls. The budget must already exclude reserved downstream costs |
| history | Up to 4,096 records with stable evidence id, source group, scope, possible count, gain, loss, acquisition price and verified flag |
| batches | One to 256 batches in tie order. Each has id, source, possible count and estimated additional cost at most the reserve |

For historical records, `possible` is the number of changeable items before the call, from 1 to 1,000,000. The sum of gain and loss must not exceed that count. New batches may have zero possible items. Record each past purchase only once in acquisition. A duplicate receipt ID with the same contents counts once. Contradictory duplicates trigger review. The advisor cannot detect fabricated identities or prove independence. Use an external evidence ledger. Money-like integers are at most a billion, except budget up to a trillion. Maximum calls is at most 256.

## How to read the decision

- `review` means the records conflict, are stale or unsuitable, or there is no fresh eligible source. Malformed input returns review and exit code 2.
- `unresolved` means fewer than three comparable source groups are available. This design threshold can miss opportunities. It is not a requirement for using the underlying host.
- `inactive` means no change is possible, no call fits, even an optimistic gain fails at the quoted estimates, or the stressed estimate does not cover the chosen costs. Check the reason.
- `consider` gives a proposed subset. No call is made. The estimate and hard reserve are separate. A returned digest identifies normalized input and cannot authenticate it.

## Calculation

Within each source, divide gain value minus loss penalty by the total number of changeable items. Average sources equally. Compute the worst average after omitting any one source. Replace the requested fraction of that average with the negative loss price. These are sensitivity scenarios, not confidence bounds. Sources that overlap history are excluded from selection. Individual gains may depend on the language, job difficulty or provider in ways this shared estimate cannot capture.

Multiply the stressed unit estimate by each batch's changeable count, then subtract its forecast cost. Take the highest positive amounts within the call and reserve limits, preferring earlier batches on ties. Recommend nothing unless their sum strictly exceeds overhead and the chosen history charge. This ranking solves the stated equal-reserve problem. Different hard prices, shared outcomes, interacting benefits or conflicting choices need another model. A positive result does not guarantee improvement. Always compare with simple strategies, including taking the most unresolved items first, and with no call.

Exact rates are returned as integer or fraction strings. Histories with many different source sizes can produce very long denominators. Keep those fields as text unless your consumer can handle arbitrary precision. At the maximum documented input size the result may be several megabytes.

No automatic history update is performed. Retain the input and result externally along with the actual expenditure, outcomes, new losses and evidence owner. Recompute from verified pairs after an observation. For rollback, stop using the extracted folder and use the preserved prior release.
