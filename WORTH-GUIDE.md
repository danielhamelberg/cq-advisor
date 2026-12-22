# Could better information pay for itself?

Use `worth` to decide whether to pay for a procedure that might improve your choice of work. It also handles a narrower case where you want to measure a model on historical examples before choosing which new jobs to send it. It reads a JSON request and returns advice. It cannot call a service, spend a budget, establish that a source is genuine or grant audit approval.

## Example with no model

You can allocate one review. Reviewing the north region would add two to five units of value after costs. East could add up to four and might lose one. West could add three or lose two. If you choose North now, even perfect information could improve your decision by at most two units. Paying two units to learn more cannot leave you strictly better off.

Extract the Advisor archive into an empty folder and run this from there in PowerShell.

```powershell
Get-Content -Raw ceiling72/price.json | py -3.11 -B -m cq_advisor worth
```

Look for `skip`, a fallback plan containing north, and a ceiling of 2. Try raising the upper end of East to six. The result changes to `review`. More information might pay, but the calculation does not predict whether it will.

### Set the limits honestly

Start with [the example](ceiling72/price.json). Use mode `price`. Give each target an ID and integer lower and upper **net** values after its own cost. Make all values, including the training fee, comparable. The limit is a count of slots that can go to any target, with at most one per target. Leaving slots empty is allowed. Values must add across targets. Different fees can be reflected in the net values, but every selection still uses one slot. Do not model a shared cash constraint this way.

The fallback minimizes the largest possible improvement a competitor could make. The worst comparison puts your selected actions at their lower values and the others at their upper values. It gives the same outcome to an action both plans use. Under the declared intervals, no possible change of selection can add more than the displayed ceiling. The `net_witness` shows one extreme comparison. Correlated outcomes may make it unattainable, so treat it as an upper bound. Missing outcomes can invalidate it. If two IDs represent the same opportunity or interfere with one another, revise the input. A learning procedure that introduces new actions or improves their outcomes changes the problem.

## Calibrate on labeled history

Use mode `learn` for batches of optional model calls. Each model call costs one unit, and each extra correct resolution is worth one unit. Keep the service, prompts, fallback and tie policy fixed. Every group is an indivisible call. First make an inexpensive guess on every job. Keep verified matches. For each unresolved job, compare model advice with the next local guess.

- With `protected` false, advice may replace a correct second guess. Count all jobs left after the first check in each target's `remaining`.
- With `protected` true, the service can verify the second guess first and offer a further independent check. Only count jobs still unresolved after both checks. Do not grant the extra check where the service does not allow it.
- In each historical batch, count the first misses whose backup is right as `kept` and the others as `missed`. Historical labels must be independently verified. The procedure excludes kept cases from the rate denominator only in the protected service. Supply a distinct digest of the actual frozen request including its contents, model and settings. Replace the sample digests before real use.
- Set `limit` to the number of calls available on new work. The separate `budget` is the maximum number of historical calls. Set `objective` to `reproduce` for the same deployment plan as inspecting the full history, or `value` to permit an early exit to the robust fallback if no completion could strictly repay the additional purchases. Already paid fees are sunk. The latter can produce a different plan.

Here is a simulated response in which advice fixes two errors and breaks none.

```powershell
$case = Get-Content -Raw ceiling72/example.json | ConvertFrom-Json
$answer = $case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor worth | ConvertFrom-Json
$case.history = @([ordered]@{
  id = $answer.next.id
  digest = $answer.next.digest
  contract = $answer.contract
  fee = 1
  state = 'checked'
  gained = 2
  lost = 0
})
$case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor worth
```

The example first asks about the wide batch and then selects the large target without needing the narrow batch. The full historical rate is still unknown. Every remaining reply gives the same selected work.

### How to read the result

- **Ask** proposes the unpaid batch with the widest possible change in signed gain. The order can lose to a simple fixed choice. If separately authorized, retain the exact original request, append its fee and verified gains and losses, then resubmit. An unusable response costs one unit and falls back to local decisions. Record state `unparsed` with both counts zero.
- **Stop** means every remaining result produces the displayed selected set under the specified learning rule. It does not show that the set will be correct. The rule multiplies each new unresolved count by the pooled signed historical gain per eligible case. It selects up to the limit in decreasing order of estimates that strictly exceed one unit. Ties prefer earlier items. With no eligible history the rule selects nothing.
- **Skip** means no selection that can be established within the remaining budget could strictly repay the extra calls. Under `value`, use the fallback. Under `reproduce`, the advisor keeps the full-history requirement and returns **review** when even the cheapest proof exceeds the budget.
- **Review** leaves the question open. Confirm the scope, permissions, limits, labels and integrity of the evidence. Never omit purchased history to fit the budget. The advisor is stateless and cannot prevent history deletion or forgery.

### What the remaining budget can buy

In `learn` mode, `alternatives` lists each selection and the range of total historical gains that leads to it. Each `fewest` is the minimum number of additional calls that could establish that selection with favorable observations. Subtracting this optimistic price from the largest possible improvement over the fallback gives its `net` ceiling.

| Field | Interpretation |
|---|---|
| `best_net` | Highest ceiling across all selections, including those beyond the current budget. |
| `best_net_within_budget` | Highest ceiling among selections that could be established within the remaining budget. Null means none is reachable. A positive ceiling alone cannot justify spending. |
| `minimum_additional_calls` | Fewest calls that could establish any one selection. |
| `worst_case_additional_calls` | Calls required to guarantee the full-history selection on every possible path. If this exceeds the remaining budget, an **ask** may still leave the decision unresolved. |

For example, consider one target with five unresolved jobs, one available deployment slot and three unprotected historical batches with two misses and two kept cases each. Each batch can contribute between −2 and +2. Deploying requires a combined gain of at least 3 across 12 cases. Even two replies of +2 leave a possible total of 2. Establishing deployment therefore requires all three calls. With only one call left, `best_net` is 1 and `best_net_within_budget` is −1. The `value` objective skips the purchase. The `reproduce` objective can still ask because a single −2 reply would establish the empty selection.

Use a distinct `scope`. Mark `current` and `reviewed` true only after checking the inputs. Use 1 to 256 targets and, for learning, 1 to 256 batches. IDs and scope accept 1 to 64 ASCII letters, digits, periods, underscores and hyphens, beginning with a letter or digit. Digests are lowercase SHA256. Use whole numbers up to one billion in magnitude, a nonnegative training fee up to one trillion, and requests up to 262,144 bytes. No change of prompt, fee, scope or ranking is allowed within the same contract. Keep a separate evidence record and the earlier archive for rollback.
