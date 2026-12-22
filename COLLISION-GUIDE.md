# Can this component possibly meet the requirements?

The offline `collision` command in CQ Experiment Advisor checks for information lost at an interface. A deterministic component cannot return different answers for exactly the same visible input. If the required outputs differ, at least one case must fail.

## Try the invoice example

Extract the ZIP into its own folder. From that folder run in PowerShell with Python 3.11 or 3.12.

```powershell
Get-Content -Raw examples/collision.json | py -3.11 -B -m cq_advisor collision
py -3.11 -B -m unittest cq_advisor.test_collision
```

The example requires both the net and gross price, but a proposed adapter transmits only an invoice number. It omits which amount to return. There is a five-unit budget. The adviser recommends checking gross first for two units and reserving three for a possible second check.

If the externally observed result is 120, record it as below. This example simulates an observation. Never invent a receipt in real work.

```powershell
$request = Get-Content -Raw examples/collision.json | ConvertFrom-Json
$plan = $request | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor collision | ConvertFrom-Json
$request.observations = @(@{ contract = $plan.contract; id = 'gross'; output = '120' })
$request | ConvertTo-Json -Depth 8 | py -3.11 -B -m cq_advisor collision
```

The adviser now recommends checking net. If the first response had been 100, gross would already have failed and the adviser would stop. If both succeed despite receiving identical inputs, review the assumption that the component sees only the invoice number. Fixes might include passing the requested amount type or separating two incompatible requirements.

## When to rely on the result

- Use a single deterministic version. Check all state visible to it, including flags, external context, caches and timing. Use the same input ID only if identical behavior really is required. Distinct input IDs may hide an opportunity to find a conflict.
- Each output ID must represent an exact, mutually exclusive result class. Distinct IDs cannot be alternative acceptable answers for the same case. Decide equality, tolerances and normalization before using the tool.
- Each row must be a distinct obligation. Count repeated examples once. The result counts rows, never independent statistical evidence. Do not send actual invoice data. Locally assigned symbolic IDs suffice.
- Prefer the full suite if it is cheaper or when full coverage is required. A quiet result means this test did not expose a contradiction. It cannot establish that the implementation is correct.
- The command reads JSON from standard input. It cannot run tests, modify the application, verify receipts, grant permissions or replace an audit. Keep the complete external record of charges and observations. If an outcome or charge is unknown, reconcile it before replanning.

## Contract

Use the exact keys in the bundled example in `examples/collision.json`. Requests are limited to 2 MB. Version is integer 1. Labels and IDs are lower-case ASCII letters, digits, hyphens, underscores or dots, starting with a letter or digit and at most 80 characters. Output numbers must be encoded as labels. Scope identifies the versioned task and environment. Set reviewed and deterministic true only after checking the assumptions above.

Provide 1 to 4,096 rows. Each has a unique id, effective input ID, expected output ID and positive integer cost up to a billion. Budget is the original limit up to a trillion. Preserve all rows, order and budget across observations. Append each directly observed row once with its id, output and the returned contract digest. The digest binds the request excluding observations. It cannot establish authenticity or detect omitted observations.

A check result names one next row and its price. Required is the remaining worst-case charge to expose a mismatch, accounting for prior observations. Spent records charges from this history. A mismatch stops the process. Conflicting results on identical inputs, an altered contract or exceeded budget require review. Inactive means no implied failure or insufficient budget. Invalid requests return review and exit code 2.

## Why this order works

For each shared input, the best possible output satisfies the largest group requiring the same answer. Subtract that group size from the total for a lower bound on wrong rows. After an observation, count every requirement different from the observed result. Sum over distinct inputs.

For an unobserved input, checking two differently labeled requirements guarantees a mismatch. Choose the cheapest row for each label and take the two lowest costs. After one successful observation only the cheapest conflicting row is needed. Compare these amounts across inputs and pick the cheapest complete plan. Any cheaper sequence permitting all checks to pass fails to guarantee an observed mismatch. This minimizes worst-case additional cost within this model. It does not optimize the average time to failure.

Stop using this separate folder to roll back. The previous release and installed audit plugin are unchanged.
