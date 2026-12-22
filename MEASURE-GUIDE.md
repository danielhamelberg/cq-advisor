# Which check should I buy next?

Use the offline `measure` command when you have several unresolved numeric decisions, reviewed predictions and a limit on equally priced observations. It can suggest one purchase, recommend stopping, or ask for review. It does not contact the source or act on its answer. Use a trusted definition or run a complete comparison when that costs less.

## Example with two report fields

A report processes two values. Its summary might be the mean, minimum or maximum. A quantity field might contain a count or sum. Two input pairs are available. Equal uses 4 and 4. Spread uses 2 and 8.

| Possible definition | Weight | Equal | Spread |
|---|---:|---:|---:|
| Summary mean | 5 | 4 | 5 |
| Summary minimum | 3 | 4 | 2 |
| Summary maximum | 2 | 4 | 8 |
| Quantity count | 6 | 2 | 2 |
| Quantity sum | 4 | 8 | 10 |

A correct decision is worth 100 units and each purchase costs 10. Run this from the extracted Advisor directory in PowerShell with Python 3.11 or 3.12.

```powershell
$d = Get-Content -Raw scope68/example.json | ConvertFrom-Json
$a = $d | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor measure | ConvertFrom-Json
$a.next
```

With a separate price for each field the first suggestion is **summary, spread**. The baseline mean has weight 5 of 10. This observation distinguishes all three alternatives. The expected improvement is half a correct decision, worth 50, for a net of 40. Quantity can gain only 40 before fees. If the same price buys both fields, switch to batch mode before making any purchase.

```powershell
$d.mode = "batch"
$d | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor measure
```

One spread purchase for both fields has conditional net value 80. The returned job is null. To simulate a receipt in the original separate mode, use the initial contract from the first command.

```powershell
$d.mode = "separate"
$d.history = @(@{
    contract = $a.contract
    state = "observed"
    job = "summary"
    probe = "spread"
    fee = 10
    readings = @{summary = 2}
})
$d | ConvertTo-Json -Depth 12 | py -3.11 -B -m cq_advisor measure
```

The remaining summary hypothesis is minimum. The next check addresses quantity. An observation can remove a candidate without establishing that the true process is even on the list.

## Fit the contract to a real job

Start with [the input template](scope68/example.json). Define the success metric, how you will verify it separately, and whether the decision is reversible. Use only inputs already approved for testing. Review the assumptions, evidence scope and actual prices externally. Treat forecast weights as estimates. Compare against keeping the current method, including all displaced successes.

- Supply UTF-8 JSON with no duplicate keys. Version is 1. Use a printable objective of 1–180 characters. The scope identifies a specific version of the process. Identifiers use 1–60 ASCII letters, digits, periods, underscores or hyphens.
- Provide 1–32 unique probes, 1–64 unique jobs and 1–128 named forecasts per job. Each forecast has a positive integer weight and one finite numeric prediction per probe in order. A null means no usable numeric response is forecast. Do not mix units. Keep the table within 48,000 cells and the request under 2 MB.
- The limit counts purchases, from 0 to 128. Benefit is the positive value of one correct decision. Fee is the nonnegative cost per purchase in those same units. Fees, benefits and weights are integers up to one million. Include overhead in the fee when material. Use a different cost model if prices vary.
- In separate mode a job can be probed once. In batch mode each probe can be bought once and must cover every job. All charges count even on expiry. Set reviewed and current to true only after checking the forecast and scope.
- For each history entry copy the issued contract digest and include job, probe, fee, state and readings. Include every purchased field exactly once. For a batch, set job to null and provide all job IDs. Use null for a missing reading. Use observed only for verified observations, expired for an unusable reading whose charge remains valid, and withdrawn to stop for review. Keep an external complete ledger. A digest detects accidental changes but cannot authenticate a report or recover omitted charges.
- Check requests one proposed purchase. Stop covers exhaustion or no positive predicted return. Review flags a problem, such as a changed contract, withdrawal or observation outside all forecasts. Invalid requests exit with code 2. Never authorize a check or change solely from this output.

## What the estimate means

Within a job the program treats identical public forecast vectors as one behavior, using their largest weight. It retains all corresponding options for review. This resists duplicated names. It is inappropriate if the actual objective requires distinguishing different labels with identical readings. For a finite report, the first compatible behavior in descending weight order wins. The program adds the weight of each alternative whose own reply would make it the winner, then divides by total weight. An unavailable prediction earns no gain. It sums gains across purchased jobs, multiplies by benefit, subtracts the fee once and breaks ties by fewer expected unavailable readings and then input order. This considers one purchase at a time.

Two finite readings match when their absolute difference is at most 2 × 10⁻¹² times the larger absolute reading. The same comparison governs pricing and replay. Version 0.31.0 evaluates this boundary exactly for the parsed numbers. Send large integer counts as JSON integers and preserve them when converting formats. JSON fractions and exponent notation are parsed as binary floating-point values. The CLI rejects decimals whose value changes on conversion back to the shortest decimal. Use integer notation for large whole counts. A calculation cannot recover digits already lost in transit. Recheck earlier conclusions near the tolerance boundary using the original readings.

The absolute tolerance is zero. A small absolute floor can hide a wrong sign near zero, while a purely relative test may exaggerate a tiny difference. Confirm the rule suits the source's precision, noise and units. Agreement on public examples never proves equivalent behavior elsewhere.

## When the failure is the experiment

Use [Retry Check](RETRY-CHECK.md) for a single job with up to two attempts and a known rejection signal. The previous standalone command still works in this directory. The combined package also accepts `py -3.11 -B -m cq_advisor retry` and `py -3.11 -B -m cq_advisor retry --protect A`. Feed them the separate retry request format. The combined interface returns review and exit code 2 for malformed input. Retain all external charges.

Test the package with `py -3.11 -B -m unittest scope68.test_measure retry67.test_engine`. The advisor has no installation or audit authority. Roll back by returning to the earlier extracted version.
