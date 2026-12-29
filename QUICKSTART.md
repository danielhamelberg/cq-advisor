# CQ Experiment Advisor 0.32.0

A standalone, offline research extension for a host that needs to choose its next experiment. It can suggest a test, identify a conditional decision, flag conflict or leave a dispute unresolved. It never acts on the recommendation. No registration, network, GPU, private key or original CQ installation is needed for local use. For one-command installation and MCP see the [README](README.md).

Extract the archive into its own directory. In that directory, use Python 3.11 or later. These examples use Windows PowerShell.

On Windows PowerShell 5.1 use distinct names even after ignoring letter case. Its JSON conversion cannot preserve two keys that differ only by case. For non-ASCII text use `Get-Content -Encoding UTF8` and set `$OutputEncoding = [Text.UTF8Encoding]::new($false)` in the current shell before the first request. The default pipeline can replace different source references with the same question mark. The examples below use ASCII names and references.

## Verify and try the advisor

Run these commands in the extracted folder. The first checks the entire release. The last uses a synthetic service fault and an earlier observation. It should recommend `trace` at a cost of 0.02, with 0.10 left before that purchase.

```powershell
py -3.12 -B verify.py
py -3.12 -B -m cq_advisor --help
py -3.12 -B -m cq_advisor plan --help
Get-Content -Raw -Encoding UTF8 examples/dispatch.json | py -3.12 -B -m cq_advisor plan
```

On Linux or macOS with Python 3.11 or later, use the following commands.

```sh
python3 -B verify.py
python3 -B -m cq_advisor plan < examples/dispatch.json
python3 -B -m cq_advisor replay < examples/replay.json
```

Use `--catalog` for JSON listing every command, example, guide and byte limit. Use `--version` to identify the release. The default without a subcommand is still `plan`. A process exit of 2 requests input repair. On exit 0 inspect the reported mode, status or advice, including any unresolved result. Always retain external receipts and costs. Read the [release notes](RELEASE-NOTES.md) before resuming earlier work.

## What if a sample can give a false positive?

Run the [synthetic example](examples/plan_noisy.json) from this source checkout. The published 0.32.0 wheel predates likelihood support in `plan` and `replay`. On Linux or macOS, use `python3 -B -m cq_advisor plan < examples/plan_noisy.json` for the first call. In PowerShell, try both steps.

```powershell
$request = Get-Content -Raw examples/plan_noisy.json | ConvertFrom-Json
$request | ConvertTo-Json -Depth 12 | py -3.12 -B -m cq_advisor plan
$request.observations += @{probe='sample'; value='pass'; source='synthetic/sample'}
$request | ConvertTo-Json -Depth 12 | py -3.12 -B -m cq_advisor plan
```

The recorded screen rules out invalid data. The two remaining explanations are equally likely. The sample passes 80% of the time with a signal and 25% without one. Its predicted pass probability is 0.525. If forced to choose, expected accuracy rises from 0.50 to 0.775, a gross gain of 0.275. Paying 0.10 leaves a net gain of 0.175.

The second call simulates a pass. The probability of a signal rises to about 0.7619. Both explanations survive, so `best_if_forced` is `proceed`, `decision` stays null and the mode is `unresolved`. See the [forecast and evidence rules](skills/cq-experiment/reference.md#other-commands) before using real observations.

## How can I limit the cost of a bad forecast?

Use [allowance](ALLOWANCE-GUIDE.md) for a reliable subset service checking successive groups of three. Reserve the cost of every possible continuation, including repeated item charges. Prefer the full report when available.

## Which corrections preserve earlier successes?

Use [swap](SWAP-GUIDE.md) for proposed changes to a one-to-one assignment only when a reliable independent source can confirm each new pair. Keep displaced partners provisional and stop on missing or inconsistent evidence. No action or approval is implied.

## Which candidates should I check together?

Use [group](GROUP-GUIDE.md) for a fixed service that reports whether every item in a subset passes. Get the full report directly when affordable. Never record a service failure as a negative result.

## Is it worth paying to learn?

Use [worth](WORTH-GUIDE.md) to compare the price of further study with the most it could improve the current decision. A positive ceiling alone cannot justify spending.

## Can I skip the remaining model calls?

Use [batches](BATCH-GUIDE.md) to select a vote weight on labeled history or leave out whole requests that cannot change a vote. Preserve the remaining contexts.

## What would overturn a decision?

Use [stress](EXCEPTION-GUIDE.md) to find the fewest unmodeled source changes that can reverse a recommendation. Supply the exceptional possibilities explicitly and keep the original evidence intact.

## When have I checked enough?

Use [decide](DECISION-GUIDE.md) to find the least expensive next check under a fixed spending cap. Choose what any shortcut must preserve. A tie in total value can still harm someone.

## Which field should I verify?

Use [match](MATCH-GUIDE.md) to compare the cost of checking each possible link in a small one-to-one assignment. Check the original source directly whenever possible.

## Which jobs are worth checking?

Use [measure](MEASURE-GUIDE.md) for priced numerical checks shared across jobs or bought separately. Use [retry](RETRY-CHECK.md) for an informative rejection within a job. Both require externally reviewed forecasts and keep charges on expiry.

## Which new test should come first?

Use [probe](PROBE-GUIDE.md) to plan equal-cost tests and reconsider missed forecasts. A small Unicode catalog is included.

## Did the interface lose information?

Use [collision](COLLISION-GUIDE.md) to check for examples that must look identical to a deterministic component but require different answers.

## Should you call the model?

Use [consult](CONSULT-GUIDE.md) to compare a batch of optional model calls against local results before spending. It can flag inadequate evidence, select no calls or suggest a subset for review.

## Preserving evidence between two stages

Use `handoff` when the next step can use an observation available only now. The [worked example](HANDOFF-EXAMPLE.md) checks two file headers. Either header alone leaves the decision open. With the original budget and the complete receipts, the advisor can recommend an observation at the right stage. A later withdrawal reopens the decision without refunding spent work. See the [request contract](HANDOFF-21.md) before adapting it. All observations must concern the same static situation. The host checks real evidence, handles user authorization and performs any permitted action.

```powershell
Get-Content -Raw examples/handoff.json | py -3.11 -B -m cq_advisor handoff
Get-Content -Raw examples/handoff_revised.json | py -3.11 -B -m cq_advisor handoff
```

## Portable checks and other tools

```powershell
py -3.11 -B check_package.py
Get-Content -Raw examples/fees.json | py -3.11 -B -m cq_advisor fees
Get-Content -Raw examples/derive.json | py -3.11 -B -m cq_advisor derive
Get-Content -Raw examples/roles.json | py -3.11 -B -m cq_advisor derive
Get-Content -Raw examples/pool.json | py -3.11 -B -m cq_advisor pool
Get-Content -Raw examples/place.json | py -3.11 -B -m cq_advisor place
Get-Content -Raw examples/configure.json | py -3.11 -B -m cq_advisor configure
Get-Content -Raw examples/schedule.json | py -3.11 -B -m cq_advisor schedule
Get-Content -Raw examples/price.json | py -3.11 -B -m cq_advisor price
Get-Content -Raw examples/rehearse.json | py -3.11 -B -m cq_advisor rehearse
Get-Content -Raw examples/joint.json | py -3.11 -B -m cq_advisor joint
Get-Content -Raw examples/route.json | py -3.11 -B -m cq_advisor route
Get-Content -Raw examples/signal.json | py -3.11 -B -m cq_advisor signal
Get-Content -Raw examples/omitted.json | py -3.11 -B -m cq_advisor omitted
Get-Content -Raw examples/witness.json | py -3.11 -B -m cq_advisor witness
Get-Content -Raw examples/maintenance.json | py -3.11 -B -m cq_advisor maintenance
Get-Content -Raw examples/stream.json | py -3.11 -B -m cq_advisor stream
Get-Content -Raw examples/dialect.json | py -3.11 -B -m cq_advisor dialect
Get-Content -Raw examples/horizon.json | py -3.11 -B -m cq_advisor horizon
Get-Content -Raw examples/clauses.json | py -3.11 -B -m cq_advisor clauses
Get-Content -Raw examples/omission.json | py -3.11 -B -m cq_advisor omission
Get-Content -Raw examples/adapter.json | py -3.11 -B -m cq_advisor adapter
Get-Content -Raw examples/metrics.json | py -3.11 -B -m cq_advisor metrics
Get-Content -Raw examples/scope.json | py -3.11 -B -m cq_advisor scope
Get-Content -Raw examples/reach.json | py -3.11 -B -m cq_advisor reach
Get-Content -Raw examples/robust.json | py -3.11 -B -m cq_advisor robust
Get-Content -Raw examples/robust.json | py -3.11 -B -m cq_advisor recognize
Get-Content -Raw examples/brief.json | py -3.11 -B -m cq_advisor frame
Get-Content -Raw examples/dispatch.json | py -3.11 -B -m cq_advisor
Get-Content -Raw examples/discover.json | py -3.11 -B -m cq_advisor discover
Get-Content -Raw examples/repair.json | py -3.11 -B -m cq_advisor repair
Get-Content -Raw examples/mend.json | py -3.11 -B -m cq_advisor mend
Get-Content -Raw examples/acceptance.json | py -3.11 -B -m cq_advisor acceptance
Get-Content -Raw examples/clarify.json | py -3.11 -B -m cq_advisor clarify
Get-Content -Raw examples/portfolio.json | py -3.11 -B -m cq_advisor portfolio
Get-Content -Raw examples/response.json | py -3.11 -B -m cq_advisor response
```

## Can we reproduce an export order?

The new `order` command constructs the rows for the next measurement. It needs no menu of possible exports. In this example a previous key suggests ascending order on the first field with nulls last. No earlier receipts are available. Two new observations are allowed.

```powershell
Get-Content -Raw examples/order.json | py -3.11 -B -m cq_advisor order
$demo = Get-Content -Raw examples/order_checked.json | ConvertFrom-Json
$demo.history = @($demo.history[0])
$demo | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor order
Get-Content -Raw examples/order_checked.json | py -3.11 -B -m cq_advisor order
```

The first batch checks whether the two supposedly unused fields matter. The second challenges the order of the four values in the remaining field. The checked example contains invented receipts for both. The result is `ORDER BY a ASC NULLS LAST, i ASC`, conditional on the [ordering contract](skills/cq-experiment/reference.md#order). The tool never sends a batch or runs a clause. For real work an authorized operator must verify the model, row identities, receipts and target system independently. Never paste production records into an example.

The default discovery procedure reserves room for separate checks. Allow five successful requests to cover ordinary rules from an empty history. The example uses `protected` to try an earlier suggestion with less budget. A limited attempt can fail. A missing result still costs a request. Supply the entire history and the original budget each time. Each new purchase also needs a free slot in the 32-entry history. The advisor stops when it cannot record the result. Do not remove contradictory evidence to make space. A challenge or an inconsistent receipt blocks a clause.

## Can another method beat the default?

```powershell
$panel = Get-Content -Raw examples/headroom.json | ConvertFrom-Json
$panel | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor headroom
$panel.records[0].seen = 'separate'
$panel | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor headroom
```

With only the distinction between clear and unclear requests, no choice improves on direct's 20 points. Even a free selector that knows each case's identity could score only 22 under the budget. The second command assumes a new observable distinction. The best replay now reaches 22 for 11 units. Charging one more unit for setup would remove that opportunity. Never invent the distinction in a real comparison. Establish whether the actor can observe it, include what it costs, freeze the rule and test on fresh independent cases. See [headroom](skills/cq-experiment/reference.md#headroom).

## Do earlier readings settle the new question?

```powershell
$request = Get-Content -Raw examples/recover.json | ConvertFrom-Json
$request | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor recover
$request.goal = 'answer'
$request | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor recover
```

The proposed scan visits sensors 2, 3, 0, 1 until the first hit. A checked hit at sensor 0 already establishes that some sensor matches. The transcript still depends on two earlier readings. Ask about sensor 2 for one unit. If positive, the transcript is known. If negative, checking sensor 3 costs three more. The expected additional cost under the supplied forecast is 14/5. With only three units available the guarantee fails, so the advisor withholds. Changing the goal to the answer alone ends the investigation immediately. [Recover](skills/cq-experiment/reference.md#recover) describes the receipt and budget rules.

## Has any outlet met its target?

```powershell
Get-Content -Raw examples/quota.json | py -3.11 -B -m cq_advisor quota
```

A verified current count of five is sufficient. The example allows nine row checks. The first proposal costs four rows at East. If four sales are independently confirmed, the next useful check costs two at East. One more sale would close the question at a total cost of six. If the first count is zero, the next useful check costs five at West. A budget of four cannot establish either answer, even with perfectly favorable observations. The command then stays unresolved without spending anything.

Use only when the goal, source, revision, full inventory and row capacities are established. Historical counts guide the order. The caller owns authorization, validation and the spending record. See [the receipt format and session example](skills/cq-experiment/reference.md#quota). For cheap local data, price a direct query first. On our public workload the checked session was slower than a simple historical order.

## Will a reusable method pay for itself?

```powershell
Get-Content -Raw examples/amortize.json | py -3.11 -B -m cq_advisor amortize
```

Assume equally good verified outcomes. Each request costs ten units directly, or one after paying ninety for setup. Between one and 100 requests may arrive. To limit the worst cost ratio against perfect foresight, serve nine directly and prepare on arrival ten. At ten requests that costs 181 against 100. To minimize the largest absolute excess, set `objective` to `regret` and prepare immediately. With at most ten arrivals, choose direct. The [cost contract](skills/cq-experiment/reference.md#amortize) explains monitoring and caps. The extension cannot purchase or install anything.

## Can another example resolve this mapping?

```powershell
Get-Content -Raw examples/migrate.json | py -3.11 -B -m cq_advisor migrate
Get-Content -Raw examples/migrate.json | py -3.11 -B -m cq_advisor remap
Get-Content -Raw examples/remap.json | py -3.11 -B -m cq_advisor remap
```

The first command finds four mappings consistent with the named source and revision. The only single input that separates them costs three. The budget is two. The second command finds two checks costing one each. The third uses a different example with five plausible mappings. No fixed pair works, but the first reading tells you which input to try next.

Replay two synthetic observations in that third example. This demonstration makes no external purchase.

```powershell
$case = Get-Content -Raw examples/remap.json | ConvertFrom-Json
$case | Add-Member -NotePropertyName history -NotePropertyValue @()
foreach ($outcome in 'A,Aa,Ab','F,Fa,Gb') {
    $offer = $case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor remap | ConvertFrom-Json
    if ($offer.mode -ne 'experiment') { throw 'No experiment offered' }
    $case.history += [pscustomobject]@{
        pin = $offer.pin
        probe = $offer.probe
        source = $case.source
        revision = $case.revision
        x = $case.tests[$offer.probe].x
        y = $outcome.Split(',')
        reference = "demo-$($offer.probe)"
    }
}
$case | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor remap
```

The checks are 0 then 2. At a total fee of three the only remaining proposal is `AFANBN`. A first output beginning with B would lead to check 1, C would settle the mapping after one check and D would contradict the forecast. Recheck the language, source and observation independently before relying on any proposal.

## Should we check the records or measure directly?

```powershell
Get-Content -Raw examples/ledger.json | py -3.11 -B -m cq_advisor ledger
```

Two records report A and one reports B. Checking a record establishes both integrity and applicability under this example's assumptions. The default tree starts with record 2. A hit sends you to the outside measurement. A miss leads to checking record 1. Under unknown dependence the worst expected expense is 90, compared with 100 for going directly outside. One possible path costs 130. Lower the cap to 100 and only the direct option remains. See the [input reference](skills/cq-experiment/reference.md) for private mixtures and their assumptions.

## Does a calculation use the right quantities?

Two independent numbers happen to be four. The expression `((A-B)*C)+B` returns 25 when A is 11, B and D are 4, and C is 3. Exchanging either B for D still gives 25. For the answer on this input alone there is no disagreement. For reuse, test a case where D falls to 2. Three candidate expressions predict 23, 25 and 31.

The following simulation supplies a reference result of 31. It leaves the second expression, `((A-D)*C)+B`. The user must have a reason to vary D without varying B. The tool can only compare the listed possibilities on the supplied assignments.

```powershell
$case = Get-Content -Raw examples/roles.json | ConvertFrom-Json
$plan = $case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor derive | ConvertFrom-Json
$event = @{pin=$plan.pin; probe=$plan.probe; value=@(31,1); source='synthetic-example'}
$case | Add-Member -NotePropertyName history -NotePropertyValue @($event)
$case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor derive
```

In the separate `derive.json` example four expressions all give four today. The planner guarantees resolution over the example panel for at most two units. The first reading can save the second check. An unexpected reading stops the process for review.

## What if later tests get more expensive?

In `fees.json`, three openings are tied at current prices. Zero-based indices 1 and 2 also tie for the best immediate value at 101/3. The planner chooses the earlier index, 1. This simulation records a zero and reveals that the next check costs twice its original price. The planner stops and proposes action 1. At unchanged prices it would instead suggest another check.

```powershell
$case = Get-Content -Raw examples/fees.json | ConvertFrom-Json
$plan = $case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor fees | ConvertFrom-Json
$event = @{pin=$plan.pin; probe=$plan.probe; value=0; later=@(2,1); source='synthetic-example'}
$case | Add-Member -NotePropertyName history -NotePropertyValue @($event)
$case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor fees
```

The `fees` command declines to buy an uninformative reading for a price discount. A flag shows where allowing that would increase the modeled return. Check the [input contract](skills/cq-experiment/reference.md) and prices before using any proposed test.

## Which check is worth buying?

Four changes compete for two slots and four cost units. Their chances of success are known separately. Their dependence is unspecified. The default `pool` policy anticipates that the decision maker will reconsider after the reading. It recommends checking item 1, using zero-based indices. A positive result supports proposing just that change. A negative result leaves the plan inactive. The minimum expected payoff is 6.38, compared with 5.20 for deciding immediately. Both figures depend on the supplied model.

```powershell
$case = Get-Content -Raw examples/pool.json | ConvertFrom-Json
$plan = $case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor pool | ConvertFrom-Json
$reading = @{pin=$plan.pin; probe=$plan.probe; value=1; source='synthetic-example'}
$case | Add-Member -NotePropertyName observation -NotePropertyValue $reading
$case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor pool
```

Changing the policy to `commit` proposes a different test worth 8.82 only if both planned responses are followed. Revising that plan on the negative reading lowers its guarantee to 5.82. The command flags the disagreement for review. Keep any required approvals intact.

## Can an answer survive a position swap?

Use `place` for six short work orders where exactly one of two answers is correct per order. It prepares two versions of the same evidence. Review them separately, without carrying over the earlier answers. Charge both reviews. The following demonstration uses simulated judgments. IDs start at one.

```powershell
$case = Get-Content -Raw examples/place.json | ConvertFrom-Json
$views = ($case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor place | ConvertFrom-Json).presentations
$reviews = @{
    original=@{pin=$views.original.pin; answer='R 101010'; source='demo-a'}
    swapped=@{pin=$views.swapped.pin; answer='R 010101'; source='demo-b'}
}
$case | Add-Member -NotePropertyName reviews -NotePropertyValue $reviews
$case | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor place
```

The tool puts orders 3 and 5 first for independent checking. Reversing all the marks still gives complete agreement and puts two wrong answers first. No command changes an artifact. See the [limits and input contract](skills/cq-experiment/reference.md).

## Which setting will work?

Two possible importers accept different settings. Both can use 001, which costs seven units. The budget is four. The planner proposes testing 010 for two units and reserves one unit for delivery. The following example simulates an observation of zero. It recommends delivering 100 for one more unit. The original four-unit limit stays in the request throughout.

```powershell
$request = Get-Content -Raw examples/configure.json | ConvertFrom-Json
$proposal = $request | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor configure | ConvertFrom-Json
$reading = @{pin=$proposal.pin; action=$proposal.action; value=0; source='synthetic-example'}
$request | Add-Member -NotePropertyName history -NotePropertyValue @($reading)
$request | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor configure
```

In a real analysis use authorized, independently verified observations. The command only replays supplied evidence. See [settings and limits](skills/cq-experiment/reference.md) for the contract and assumptions.

## When can one schedule satisfy both goals?

A workshop can offer ten places or save ten funding units. The two individually optimal plans each give up the other benefit entirely. If the decision maker explicitly permits a shortfall of one on each measure, jobs 2 and 3 together deliver nine places and nine funding units. They fit the same budget. The planner finds that third schedule. With zero shortfall it asks which objective governs.

```powershell
$event = Get-Content -Raw examples/schedule.json | ConvertFrom-Json
$event.tolerance = @(0, 0)
$event | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor schedule
$event | Add-Member -NotePropertyName objective -NotePropertyValue 'access'
$event | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor schedule
```

The last command simulates a confirmed priority and chooses job 0. Omit tolerance to require zero shortfall. Use the objective contract if the user requires an explicit priority even when a shared plan exists. Do not infer consent to trade quality away.

## What if an extra pass has an uncertain price?

The price example assumes that you want to minimize the largest possible loss relative to knowing the price for free. It compares a routine, targeted and exhaustive approach over four tasks. The targeted approach has worst loss 42. A reliable price inquiry brings it down to 12 including the fee and lost resources. The tool proposes asking. It contacts nobody.

The rehearsal example asks a different question. Would a rule learned from past interventions have helped on another source? The proposed rule earns 13 points after setup when each source is excluded in turn, versus 21 for always intervening and 24 for a simpler learning rule. The advisor stays inactive. These numbers come from nine simulated pairs. They illustrate a failed candidate, with no authority to deploy or adapt anything.

Read [the interface](skills/cq-experiment/reference.md) for all assumptions. The optional [history module](learning/README.md) can form a hypothesis from externally reviewed observations. Its real-data path is disabled by default.

## Should you ask about the priority first?

In `examples/joint.json`, a status check costs 2. Asking the user to choose speed or power costs 12. If the express route is closed, both objectives favor Standard. Under the supplied weights, checking first reduces the expected cost from 13 to 5 while still reaching a supported answer every time. The worst case costs 14 either way.

Try a simulated closure. Change the reading to 1 to see the branch where the question matters.

```powershell
$job = Get-Content -Raw examples/joint.json | ConvertFrom-Json
$plan = $job | ConvertTo-Json -Depth 15 | py -3.11 -B -m cq_advisor joint | ConvertFrom-Json
$job | Add-Member -NotePropertyName history -NotePropertyValue @(@{test=0; reading=0; source='demo-status'; plan_pin=$plan.plan_pin})
$job | ConvertTo-Json -Depth 15 | py -3.11 -B -m cq_advisor joint
```

Use the contract that matches the real requirement. Choose `plan` if a common action suffices, `intent` when you must establish the goal before recommending an action, or `first` when you must ask before buying evidence. Start a new request to change the contract. By default the planner can leave an expensive branch unresolved. Set `require_resolution` to true to require a supported decision on every modeled branch. If that is impossible the planner stops.

## Try the other new tools

- `route` proposes a reading of a short equipment request or returns a focused prompt for a host. It makes no model calls. Check the original requirement. In the example the pulse limit was withdrawn, so the fewest slots wins.
- `signal` takes an independently established priority. For the supplied controllers, minimizing powered pulses picks `00`, while minimizing slots picks `1`. Both predict lamp 1 for A and 0 for B.
- `omitted` prices the possibility of a missing explanation. This deliberately selected example gains only about 0.249 over an immediate choice under the stated assumptions. A floor of 68 on unlisted behavior can coexist with a gain of 21 in a listed situation.
- `witness` proposes short inputs to compare two deterministic formatters. Supply observed outputs as text. Recheck any difference independently. Failure to find a difference leaves equivalence unresolved.

See the [request formats](skills/cq-experiment/reference.md) for limits and how to continue. These are development examples. They establish no improvement in general host performance.

## Try a purchase with a fixed objective

The maintenance example has three equally likely workloads. Saving CPU work is the stated objective. The expected gain from patching immediately is 2/3. Diagnostic X costs two and raises expected net to 13/3. Its plan says to keep the current version on a zero and patch on a one. If the objective is latency, patch immediately. Omit the objective to request clarification.

The following illustrative observation uses a simulated source. Supply an actual independently obtained reading and a unique reference for any real use. The tool has no external access.

```powershell
$request = Get-Content -Raw examples/maintenance.json | ConvertFrom-Json
$first = $request | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor maintenance | ConvertFrom-Json
$request | Add-Member -NotePropertyName prior_pin -NotePropertyValue $first.plan_pin
$request | Add-Member -NotePropertyName observation -NotePropertyValue @{probe='X';reading='0';source='simulation-1'}
$request | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor maintenance
```

The answer is K. Two points have been spent and one remains. This is a consistency check on the supplied data. A plan pin cannot prove that the reading was taken later or by an independent source. Keep a separate record of the original request, forecast and actual acquisition.

## Try a queue or a generated input

Stream compares one-step updating with paying to learn about a shared source. In the example, checking costs 0.44 in current net value but adds 0.512 in future value. The expected job charge is 2.64 including the initial report. The choice is sensitive to the assumed source behavior. There is no hard budget enforcement in this command.

Dialect proposes a printable record for a disposable Python CSV reader. Treat probes as data only. Do not execute, paste into a spreadsheet or send to an operational system. Supply the record, parsed row and receipt in history. If the listed fit is also consistent with an unlisted punctuation escape, the CLI withholds the answer. Other omissions, including letter escapes, can still fool it. See [the interface](skills/cq-experiment/reference.md) for all assumptions.

## Try a decision that changes with evidence

The horizon example spends two points to learn how to route three later jobs. A check has no immediate payoff. It raises the expected total from 9 to 14.2 if the specified signal works. Compare the next two illustrative observations separately.

```powershell
$queue = Get-Content -Raw examples/horizon.json | ConvertFrom-Json
$queue | Add-Member -NotePropertyName history -NotePropertyValue @(@{choice='sample';signal='yes';source='demo'})
$queue | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor horizon
$queue.history[0].signal = 'no'
$queue | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor horizon
```

The first continuation suggests rerouting. The second keeps the normal route. Both have one point left. A reversed instrument can make every purchased reading harmful. Check its orientation independently before relying on a forecast.

## Other examples

Clauses traces an interpreted metric to one of two clauses. Check the entire request, including restrictions, before using a ranking. Omission compares prices against previous errors on apparently unanimous cases. The historical method lost to deferral on an independent development panel. Treat the scores as sensitivity analysis. Adapter inspects matched development ledgers. It never trains a model or installs an adapter.

Metrics compares four channels and asks for clarification on a vague third request. Scope proposes B today and leaves tomorrow's preference unresolved. Reach detects that no affordable experiment can support a premium display under the sample cap. Robust plans for one faulty source. Recognize tests a shortcut for two outcomes. Neither runs any experiment.

The brief identifies stalled progress. Dispatch selects a trace. Discover proposes an input that distinguishes competing formulas. Repair ranks one test for a supplied menu of numerical patches. Mend synthesizes a candidate expression from a short log. See the [worked examples](skills/cq-experiment/example.md) for the observation loop.

Read [the skill](skills/cq-experiment/SKILL.md) to use it from an assistant or [the interface](skills/cq-experiment/reference.md) to call the planner. The optional [reuse module](learning/README.md) requires separately reviewed data. The included demo is simulated and must remain separate from any real review.

Acceptance prices the host's stated refusal policy. Use threshold 1 when unresolved guesses have no value. Clarify asks which stakeholder objective matters. Portfolio enumerates feasible combinations under a stated interpretation. Response fits simple discrete-time laws and proposes tests against rival explanations. All examples are synthetic.

For two surviving deterministic hypotheses, set `"shortlist": true` next to `"case"` to return only the best separating experiment. If a checked simple rule already solves the task, spare the cost of the general planner. Specifying `"objective_mode": "agreement"` gives zero decision credit unless the remaining explanations have a common optimum.

All recommendations depend on the input assumptions. Forecasts can fit the grid yet fail on other inputs. A model-generated suggestion cannot authorize an intervention. The extension cannot produce a CQ gate or verdict. Keep the existing audit tools and approval path separate. To roll back, stop using the extension. No system changes are needed.
