# Choose the next test

Use `probe` when each test costs one unit and can expose several different problems. It prioritizes uncovered problems and discounts explanations that have repeatedly failed to predict them. The program does not run tests, inspect applications, approve decisions, or certify results.

## Try a small decision

Extract CQ Experiment Advisor to its own directory. From that directory with Python 3.11 or 3.12 in PowerShell, run the following.

```powershell
Get-Content -Raw examples/probe.json | py -3.11 -B -m cq_advisor probe
py -3.11 -B -m unittest cq_advisor.test_probe
```

The example's first test might expose two problems. A similar test addresses just one of them. A third test examines a different operation. If only trimming failed on the first attempt, the procedure will prioritize the different operation. Here is that simulated branch.

```powershell
$q = Get-Content -Raw examples/probe.json | ConvertFrom-Json
$plan = $q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor probe | ConvertFrom-Json
$q.observations = @(@{contract = $plan.contract; id = 'first'; found = @('trim')})
$q | ConvertTo-Json -Depth 10 | py -3.11 -B -m cq_advisor probe
```

The next recommendation is `new`. In an operational decision, record only results you verified outside the tool. A checked test with no differences has an empty found list. Missing evidence is different. Reconcile incomplete checks before resuming.

## Generate candidate characters for a migration

```powershell
$q = py -3.11 -B -m cq_advisor.scalar_probes len lower isalnum isdecimal | ConvertFrom-Json
$q.probes | ConvertTo-Json -Depth 10
```

The catalog includes 21 examples constructed from rival string representations, character mappings and Unicode category changes between Python 3.11 and 3.12. Probe IDs are a lowercase u and a six-digit hexadecimal scalar. For example, `u011f50` represents U+11F50. Inspect how your application stores, interprets and displays the input before testing. Avoid sending control characters through channels that alter them. Prefer isolated fixtures.

Supported goals are capitalize, lower, swapcase, title, upper, isalnum, isalpha, isdecimal, isdigit, islower, isnumeric, isprintable, isspace, istitle, isupper, len, strip, lstrip and rstrip. Choose only the operations that apply. Define what counts as equivalent and which outcome is required. Set a scope for this system and version. The generated request begins with reviewed set to false. Only after independent review, set it to true, choose the limit and pass the request to `probe`. The catalog is frozen. It missed newer case mappings, and one storage conversion may appear to affect many different operations. Test storage separately.

## Other domains

Use the structure of examples/probe.json. A goal is a distinct checkable problem. Each forecast maps a goal to one or more reasons it might be exposed. A failed prediction halves the weight of the same reason for the same goal. For each unexposed goal the strongest remaining reason contributes its weight. Sum these weights, choose the largest and break ties in listed order. Divide score_units by scale to recover the score. It is a priority, not a probability. The method looks one step ahead and can prioritize the wrong input.

- Use version 1. Scope, identifiers, cause and goal names are lowercase ASCII letters, digits, dot, underscore or hyphen, 1 to 80 characters, beginning with a letter or digit.
- Supply 1 to 256 unique goals, 1 to 4,096 uniquely named tests, and 1 to 256 unique causes per forecast goal. Empty forecasts are allowed. Keep input below 2 MB. Remove duplicate tests and group shared failure causes before use.
- Limit is an integer from zero to 128. Reviewed and explore are booleans. If explore is true, the earliest unused test may be suggested when no positive forecast remains. Otherwise the adviser stays inactive.
- Append one observation per completed test with the contract digest, test id and found list. Keep the complete ordered history and the original budget. The digest covers everything except observations. It cannot authenticate evidence, recover missing costs or detect renamed equivalents.
- Check means one next suggestion. Stop means the limit, goals or tests are exhausted. Review means a changed contract, questionable input or excess spending. Malformed input exits with code 2.

Run a full sweep when affordable. Keep a fixed order as a comparison. The revised catalog improved coverage on two additional engines, but adapting the order did not improve the final count. The package uses the Python standard library. To roll back, return to your preserved earlier version.
