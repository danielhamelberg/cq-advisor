# Worked example

A synthetic order was delayed. A heartbeat has ruled out the queue and left cache and worker explanations equally likely. The [request](../../examples/dispatch.json) uses the fraction of correct diagnoses less diagnostic expense.

The trace costs 0.02 and separates the two surviving explanations. A hit favors cache, a miss favors worker. Its gross expected gain is 0.50 and its net gain is 0.48. The more expensive dump yields the same partition. The remaining budget after the heartbeat is 0.10.

Add a synthetic trace reading of hit with a new source locator to the observations. The loop recommends the cache decision and no more tests. A late reading instead contradicts the heartbeat and requires review. This example does not restart a service.

The [discovery example](../../examples/discover.json) starts with two records and six surviving expressions. On the proposed input (1, 3, 7), a simulated reading of 3 leaves only max(west,east) in the grammar. A real user would still need evidence about omitted rules such as caps, thresholds or exceptions.

## Recover a numerical rule

In the [repair example](../../examples/repair.json), all three expressions agree on the logged result. Test X costs one and all predict 5. Y and Z distinguish every listed expression. Z costs three instead of seven. Its predicted outcomes are 7 for K, 5 for A and 3 for B. Replay with a simulated measurement of 5.

```powershell
$r = Get-Content -Raw examples/repair.json | ConvertFrom-Json
@{ case=$r.case; test="Z"; value=5 } | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor repair
```

This selects A. A reading of −2 rules out every listed option and produces D. In the [open version](../../examples/mend.json), the starting code is min(x,y) and there is no replacement menu. Using simulated measurements of −17 at (−17, −20) and −20 at (−20, −20) leaves max(x,y) within the generated library. Total expense is six points.

```powershell
$r = Get-Content -Raw examples/mend.json | ConvertFrom-Json
$r.observations = @(@(-17,-20,-17),@(-20,-20,-20))
$r | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor mend
```

The example illustrates an update, with no permission to edit a program. Do not copy simulated readings into an actual record.
