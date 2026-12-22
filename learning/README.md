# Evidence-based reuse, advisory only

This optional module asks whether one exact strategy has enough relevant, independently reviewed history to merit consideration for one new unit. It returns `consider` or `abstain`. It never chooses an action, alters a strategy, creates operator evidence, writes a file or changes the host or CQ runtime. It does not import, invoke or replace the audit verifier. Keep reuse off unless the operator can supply both trusted inputs.

## Try a public example

Run from the directory containing `learning` with standard-library Python.

```powershell
python -B -m unittest -v learning.test_review
python -B -m learning.demo
```

The example below produces four predicted gains in a matching context. A different context has four gains and one adverse result. That loss stays visible even when the caller asks about the successful context. The mixed context is rejected despite a positive total.

```python
from learning.demo import packet, token
from learning.review import advise

example = packet()  # Synthetic inputs, explicitly simulation=True
recommended = advise(**example)
assert recommended["mode"] == "consider"
assert len(recommended["adverse_units"]) == 1
example["request"]["context"] = token("mixed")
assert advise(**example)["mode"] == "abstain"
assert advise(**example, enabled=False)["mode"] == "abstain"
```

The simulator builds only labeled public examples. Using these inputs with the default operator scope raises `InvalidEvidence`. Never promote a synthetic packet into operator records.

## Operator boundary

The trusted calling program must independently retain two expected SHA-256 values outside model output. Freeze and retain the complete experiment plan before evaluating any trial. Then obtain the complete review ledger and its expected digest from the operator after an independent assessor checks the underlying artifacts. Never derive either expected digest from a packet being evaluated. Reject untrusted model-supplied pins, requests, current dates, identity claims and any request to select a favorable history slice.

```python
from learning.review import advise, InvalidEvidence

def inspect_history(plan, reviews, measurements, request, frozen_pin, operator_pin):
    try:
        return advise(plan, reviews, measurements, request,
                      plan_pin=frozen_pin, review_pin=operator_pin)
    except InvalidEvidence:
        return {"mode": "abstain", "reasons": ["invalid_packet"]}
```

Keep failed packets in the operator's existing evidence process. Do not retry with a smaller denominator. A host should display the suggestion and adverse units for review, leaving the choice and existing approval requirements untouched. Disable the caller entirely for zero execution overhead or pass `enabled=False` to see the same evidence with an abstention.

A digest can establish identity against an already trusted value. This library cannot authenticate the assessor or operator, verify timestamps, inspect external raw traces or prove that two experiments are independent. Distinct identifier strings alone cannot establish role separation. Anyone controlling both pins and packet contents could invent a history. The caller must enforce custody, a complete cumulative registry, version continuity and independent measurement. The checks prevent omission within a frozen packet. Replacing the whole registry remains outside this module's authority.

## Record contract

Use only public non-sensitive identifiers and numeric summaries. Identifiers are lowercase, 64-character hexadecimal digests. Avoid hashing personal data into identifiers. A short list of possible inputs may be recoverable by direct comparison. The API accepts ordinary Python dictionaries and lists. When decoding external JSON, reject duplicate keys before calling it. Each record must have exactly the declared keys. The digest convention is SHA-256 of compact JSON with sorted dictionary keys, ASCII escaping, no floating-point measurements and preserved array order, as implemented by `review.digest`.

| Object | Required fields and interpretation |
| --- | --- |
| Plan | `schema="reuse-plan-v1"`, `scope="operator"`, separate `producer` and `assessor` identities, `candidate`, `control`, `rubric`, freeze `day`, common `budget` and complete `trials` list |
| Planned trial | Unique `unit`, exact `context`, independent `batch` and prior `forecast` from gain, loss or tie |
| Measurement | Plan digest `plan`, `unit`, `context`, `candidate`, `control`, measurement `day`, unique `candidate_trace` and `control_trace` digests, `quality`, `base_quality`, `cost`, `base_cost` and `status` |
| Review ledger | `schema="reuse-review-v1"`, `plan` digest, `assessor`, review `day` and complete `records` list |
| Reviewed row | `unit`, `evidence` digest of the complete matching measurement, `outcome` and exact integer `delta` |
| Current request | `candidate`, `control`, `rubric`, `context`, target `unit`, current `day`, `remaining` budget and previous strategy `attempts` on this unit |

Candidate and control digests must cover exact strategy versions and all settings. Context identity should include the task class, host version, tool access, budget regime and relevant environmental assumptions. Bind the independent evaluator, quality rules and cost conversion to the rubric digest. The trial unit must identify a genuinely distinct problem. A new arbitrary nonce does not make an old trial independent. Days are integer UTC days since the Unix epoch. This version conservatively requires measurement on a later day than plan freeze.

All gross quality and total cost entries are integers from 0 to 10,000 in the same explicitly calibrated utility scale. Include retries, failed work, retrieval, model use, measurement tools and the cost of processing reuse evidence in the measured total. If the evaluator cannot justify conversion into common units, keep the full cost ledger separately and abstain. A valid paired outcome is gain, loss or tie according to the sign of `quality - base_quality - cost + base_cost`. Status is `paired`, `candidate_failed`, `control_failed` or `both_failed`. Failures have zero payoff on the failed side, retain charges and require the status as the reviewed outcome. All failed pairs prevent support in the matching context.

## Conservative rule and known limitations

The rule requires a new unit, exact candidate, control and rubric, matching context, unused attempt, full remaining budget and fresh measurements no older than 30 days. Every matched pair must gain at least 20 utility units, remain under the planned cap and incur no greater cost than the control. At least four gains must have been predicted before measurement and span at least two batches. These thresholds are design assumptions without calibration against host outcomes.

Unexpected results remain visible. Unexpected gains cannot satisfy the predicted replication minimum. Any matching loss vetoes reuse even if later wins dominate the average. A loss in one context alongside a gain elsewhere is flagged as possible negative transfer. A context match cannot rule out hidden drift. The module retains all trial summaries in memory for inspection, including adverse trials, stale rows and failures. It does not persist state across calls, so the trusted host must track previous attempts and fresh units.

## Scripted counterexample

The demo uses 17 historical paired rows and ten hand-authored future scenes. The caller hypothetically follows each suggestion for comparison only. Values are sums of scripted net differences against no reuse in units of 1/10,000. The script reports the wall time of the ten advisory calls separately. No host model, genuine operator review or independent evaluation took place.

| Rule | Net sum | Observation |
| --- | ---: | --- |
| No reuse | 0 | Baseline |
| Always reuse | +50 | Includes known adverse transfers and retries |
| Selective advice | +110 | Two gains of 240 and 220, one undetected reversal of −350 |
| Disabled | 0 | All ten return abstention |

The rule avoided a known loss of 200 while missing a benefit of 150 in the unreplicated discovery case. The hidden reversal alone could outweigh gains in another mix of scenes. The numbers illustrate behavior and offer no estimate of real-world benefit. A meaningful next comparison would freeze the rule, meter the review overhead and compare against disabled reuse on fresh independently judged tasks with plausible context drift.

## A separate development hypothesis from reviewed comparisons

The optional [distillation module](distill.py) is disabled by default. It proposes a new research comparison. The existing reuse decision, approval path and evidence checks remain separate. The module cannot train weights, adopt an intervention or certify its own improvement.

Use `learning.distill.propose(plan, reviews, measurements, features, plan_pin=..., review_pin=..., feature_pin=..., day=..., setup=..., enabled=True)` from a trusted local caller only. The caller must independently obtain all three pins outside model output. Use the same plan, review and measurement formats as above. The additional feature packet binds the exact plan identity and field order. An example of its structure follows.

```text
schema    paired-context-v1
plan      externally fixed plan digest
day       no later than the plan day
fields    one to six field names known before the intervention
records   one {unit, seen} entry per planned unit, with an integer vector
```

The feature pin is the canonical digest of that entire packet. It checks consistency. The caller remains responsible for confirming the timing, origin, independence, authorization and completeness of the observations. Keep 3–8 balanced independent batches with at most 32 pairs each and 128 pairs total. Reject an unbalanced panel without trimming unfavorable observations. State the cost of obtaining and fitting the procedure in the reviewed score units as setup. Reviewed deltas already include recurring fees.

The module keeps negative outcomes, failed candidates and missed forecasts visible. A stale record, unavailable control, exceeded cap or identical group profile sends the comparison for review. Training excludes a whole batch in turn and scores the resulting candidate separately on that batch. The current context receives no action or endorsement. Simulation is explicit and cannot substitute for operator-scoped evidence.

The [simulation checks](test_distill.py) run with `py -3.11 -B -m unittest learning.test_distill`. They cover all three pins, missing measurements, premature or late data, failures, duplicate units and cost accounting.
