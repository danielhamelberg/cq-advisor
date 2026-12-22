# What must you check before deciding?

Use `decide` when you have a finite menu of plans, a limited budget to verify facts, and a way to score how each fact affects each plan. The tool recommends one check at a time. It stops as soon as the remaining possibilities support the same decision under your chosen criterion.

Use the authoritative source directly if retrieving everything costs less. This advisor has no access to calendars, services or private records. It makes no purchases and cannot authorize an action.

## Try a scheduling decision

In the extracted Advisor directory, use Python 3.11 or 3.12 from PowerShell.

```powershell
$q = Get-Content -Raw decision70/example.json | ConvertFrom-Json
$r = $q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor decide | ConvertFrom-Json
$r
```

Choose early, late or split training. The office attendance is known. Each of two teams has two possible attendance patterns. Confirming the west team costs one point, while confirming the east team costs three. The budget is four points. CQ recommends checking west first. If west confirms zero people early, twelve late and six split, late wins under either possible answer from east. Otherwise the advisor asks about east.

To try that first result with a **simulated** answer, run

```powershell
$q.history = @(@{
  id = 'west'
  contract = $r.contract
  state = 'verified'
  fee = 1
  values = @(0,12,6)
})
$q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor decide
```

The advisor stops with `late`, one point spent and three remaining. Changing the simulated values to `@(9,0,6)` instead leads to the east check. The uniform average is 2.5 points and the maximum is four. With a cap of three, CQ reports the shortfall before any purchase. In a real decision never supply a simulation as evidence.

## Choose what must remain true

Plans are scored by adding all source contributions. The first plan in the input wins an exact tie. Set `promise` explicitly.

| Setting | What must hold for every remaining combination |
|---|---|
| `plan` | Choose exactly the same named plan that full information and the tie rule would select. This is the conservative default to use. |
| `people` | Every source receives the same contribution as in that fully informed plan. In the example each source is a whole team. For individual protection, each affected person must have a separate contribution. |
| `value` | Total value is optimal. A tie may shift benefit from one source to another. Use only if that is acceptable. |

For a stopped choice, `max_sources_with_changed_value` counts the largest number of sources whose contribution could change relative to the fully informed tie rule. It counts sources, not individuals. Do not equate aggregate value with fairness.

## Prepare a real request

* Give the problem a stable `scope`. Use 1–64 unique `plans` and 1–64 uniquely named `sources`. Identifiers are at most 48 ASCII letters, digits, underscores or hyphens and begin with a letter or digit.
* For each source give its `id`, a positive integer `fee` up to one million, and `outcomes`. Each outcome is a vector of integer contributions in plan order, between minus and plus one billion. A single vector is known. Two distinct vectors represent uncertainty. Identical vectors collapse to one. At most eight sources may remain uncertain. The total integer `budget` is 0–64 million.
* Set `current` and `reviewed` to true only after checking freshness, completeness, the meaning of the objective and the allowed combinations. Combine correlated facts into a single source when that represents their joint behavior faithfully. The advisor treats every combination of remaining outcomes as possible. It cannot detect a missing real-world alternative.
* Start with an empty `history`. Copy the contract and source identifier for every paid check. Use `verified` and `values` only with an independently verified result. An unavailable answer is `expired` without `values`. Its fee remains spent and the source cannot be bought again. A new observation outside the listed possibilities requires review. Preserve all receipts externally. The contract binds inputs and cannot authenticate a result or detect an omitted fee.

## Interpret the answer

* **check** gives the next source and price. The policy minimizes average additional spend over equally weighted combinations, subject to the budget holding on every successful observation path. Ties favor lower worst cost and then earlier source order. The estimate assumes future checks return valid results. Expiry can make a decision impossible.
* **stop** gives a decision that meets the selected criterion within the supplied alternatives. It is conditional advice. Confirm independently before acting.
* **review** withholds a decision for an unsupported request, stale data, inconsistent observations, missing evidence or inadequate budget. For supported inputs, `minimum_worst_cost` is the least remaining budget that could guarantee resolution with valid checks. A null value means unavailable evidence prevents a guarantee.

The ranking reflects the stated finite model. Changing unasked questions in an AI prompt can also change the answers to retained questions. The guarantee applies to fixed observation values. Treat any model reply as a forecast unless independently verified.
