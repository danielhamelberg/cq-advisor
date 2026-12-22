# CQ Retry Check 0.1.0

**If you have two attempts, a useful rejection can change which option you should try first.** This offline advisor compares opening choices and their best affordable follow-ups. It also has a conservative mode for an already allocated retry. It never runs a test, authorizes a change, approves evidence or installs a plugin.

## Try a decision

Unzip into an empty directory. From that directory run these PowerShell commands with Python 3.11 or 3.12. The package uses the standard library only.

```powershell
py -3.11 -B -m unittest retry67.test_engine
Get-Content -Raw retry67/example.json | py -3.11 -B -m retry67
```

The example is a missing transform. The prior weights for A, B and C are 5, 3 and 2. Success is worth 10 and each attempt costs 1. Checking B first has only a 30% chance of immediate success. But a verified rejection returns **low** when A is right and **high** when C is right. That gives a complete path in the supplied model, with an expected cost of 1.7 and net value of 8.3. Trying A first leaves B and C indistinguishable if A fails. Its best follow-up is B, with net value of 6.5 for the pair. With only one attempt the answer changes to A.

```powershell
$d = Get-Content -Raw retry67/example.json | ConvertFrom-Json
$d.slots = 1
$d | ConvertTo-Json -Depth 10 | py -3.11 -B -m retry67
$d.slots = 2
$d.history = @(@{scope="demo-v1";action="B";fee=1;result="high"})
$d | ConvertTo-Json -Depth 10 | py -3.11 -B -m retry67 --protect A
```

The final command simulates a verified high reply after B failed. The operator already reserved A as a fallback. The output suggests C, reports `refuted`, retains the first charge and leaves one unit of budget. Changing the reply to `@expired` keeps A. Use an actual verified reply in practice. The script does not check the truth of a report.

## Choose a mode

- **Default** maximizes expected reward less fees over the remaining horizon, including the option to stop. If tied it favors lower expected spending, then earlier input order. An option with no chance of immediate success can be useful purely as a diagnostic. Fractions in the output are exact conditional values. Earlier charges are reported separately. An empty next action means the branch should stop.
- **`--protect A`** accepts a single failed check and an already allocated backup A. If A is still possible and has positive expected net value, it stays. Only a current refutation permits switching, and the replacement must have positive value and cost no more. Cases such as an unpriced backup, a withdrawn observation or a possible but uneconomic retry are held for review. Keep the original queue, scope, prices and budget external. Do not send a held job to another queue automatically.

With accurate complete forecasts, a genuine rejection and a funded profitable backup, replacing a refuted backup cannot displace a success. The proof is short. If that backup would have succeeded, the actual world predicting its success is still compatible with the report. The replacement condition is then false. This argument fails if the response is wrong, the menu misses the actual world, the scope changes or the retry is reassigned to another job. In a historical simulation with context votes, accurate replies rescued 17 jobs at unchanged check count. Reversing the informative replies instead lost 38. The later 32 examples gained none.

## Supply a reviewed forecast

Edit a copy of [the complete example](retry67/example.json). Use a UTF-8 JSON object up to 65,536 bytes with unique field names.

| Field | Meaning |
|---|---|
| `version`, `objective`, `scope` | Version 1, a printable nonblank objective up to 180 characters, and a stable identifier for this specific job and forecast. Bind the full inputs to the external record. |
| `options`, `fees` | 1–24 distinct identifiers and corresponding integer charges. A charge must cover any required response. |
| `limit`, `slots`, `reward` | Original total fee ceiling, one or two original attempts, and positive value for the first success. Values and fees use the same units. |
| `worlds` | 1–256 mutually exclusive forecast records. Each has an `answer`, positive integer `mass` and an array `feedback` in option order. Use JSON null for the one successful option. Supply the predicted rejection tag for every other option. |
| `history` | Zero to two ordered records of the original scope, action, actual fee and result. Keep every paid attempt even on a withdrawal. |
| `reviewed`, `current` | Booleans supplied by the operator. Both must be true for any suggestion. These flags confer no authority. |

Identifiers and ordinary tags contain 1–60 ASCII letters, digits, periods, underscores or hyphens. Quantities are integers between 0 and 1,000,000 within the bounds above. For duplicate descriptions of the same world split its original mass. Identical forecasts for one answer are summed. Distinct outcomes or independent sources need an external joint model. Use a single ordinary failure tag for every rejection if no reliable diagnostic will be available. Never invent a distinction from an unavailable answer. The advisor assumes a stable truth and a complete set of deterministic forecasts for this job.

| Reported result | Interpretation |
|---|---|
| Ordinary tag | Verified failure with a still valid response |
| `@expired` | Failure remains verified, extra signal has expired |
| `@withdrawn` | The observation cannot be relied on. Hold with charges preserved |
| `@success` | A separate verifier reports success. Stop if consistent |

A `suggest` status is provisional. Review the full cost and operational risk before acting. `stop` reflects an external report. `hold` requires no further attempt on this advice. `invalid` means the input could not be used. Retain the external charges even if no amount can be recovered. The operator keeps records of spent time, failed actions and evidence. The program cannot detect a missing history entry or a plausible false reply. It has no persistent state and no access to the original CQ approval channel.
