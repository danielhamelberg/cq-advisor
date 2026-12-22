# What could overturn this decision?

Use `stress` after choosing a plan when some assumptions might be incomplete. The tool finds the fewest sources that would have to move outside their ordinary forecasts to change the decision. It also measures how much total value could be lost within your stated limit. Everything runs offline on the alternatives you supply.

## Try it locally

From the extracted Advisor directory, in PowerShell with Python 3.11 or 3.12, run

```powershell
Get-Content -Raw pressure70/example.json | py -3.11 -B -m cq_advisor stress
```

The example continues the [training schedule](DECISION-GUIDE.md). Late training would win if the west team’s previous pattern holds. Now suppose that pattern was an assumption and the team could actually be available only for early or split training. The advisor finds one departure sufficient to overturn the decision. In one compatible scenario the scores for early, late and split are 16, 1 and 12. The proposed late plan loses 15 points.

Check the west team’s availability before proceeding. The example is hypothetical. Never record a counterexample as a verified observation.

## Supply the possible outcomes

1. Set a short `scope` and name the `proposal` in your ordered list of `plans`. The first listed plan wins exact ties. Use unique identifiers of up to 48 ASCII letters, digits, underscores or hyphens starting with a letter or digit.
2. Enter up to 64 plans and 64 sources. Give each source a unique `id`, a list of 1–16 `ordinary` alternatives and a list of 0–32 `exceptional` alternatives. Each alternative has one integer value per plan in the original order, from minus to plus one billion. Values add across sources. Repeated alternatives collapse. An alternative also listed as ordinary is treated as ordinary.
3. Keep genuinely verified, current facts fixed using a single ordinary vector and no exceptional alternatives. If a previously verified exception consumes part of a global limit, reduce the remaining limit accordingly. Do not treat forecasts or repeated opinions as confirmed facts.
4. Set `limit` to the largest number of sources allowed to take an exceptional alternative simultaneously, from zero to the number of sources. If no smaller limit is justified, cover all sources. Mark `current` and `reviewed` true only after checking the data and the meaning of the objective.

## Interpret the result

* `first_change` gives the fewest departures that could alter the named winner, even on a tie. `first_loss` requires strictly lower total value. Zero means the ordinary alternatives already suffice. Null means no listed combination can cause that outcome.
* `first_witness` shows a scenario with the minimum number of departures. This may exceed the current limit. `within_limit` shows a strongest challenge under the limit, or null if none exists. The reported values are a possible joint scenario.
* `maximum_loss` gives the largest possible total shortfall within the limit. `loss_curve` shows this shortfall for each limit from zero to the number of sources. An unchanged total can still conceal different beneficiaries. Check people separately.
* `unchanged` applies only within the given alternatives and cap. `review` means data are stale, unreviewed, malformed or unsupported. No result validates a source, issues a command or grants authority.

The test compares each competing plan with the proposal on the same row outcomes. It adds each row's largest ordinary advantage, then the largest positive extra advantages up to the exception limit. This works because the scores add and all combinations within the limit are allowed. It gives no probability estimate. Shared restrictions or hidden dependencies can make a witness impossible. Missing alternatives can hide real failures. A direct authoritative lookup is preferable when available and inexpensive.
