# CQ Advisor 0.32.0

This release packages the 0.31.0 decision engines for standalone use. It adds a CLI entry point, a local stdio MCP adapter, five synthetic demonstrations, searchable commands and examples bundled with the wheel. The CLI works without the MCP extra. Existing `python -m cq_advisor` commands and JSON histories remain supported. See [setup](README.md) and [verification](docs/releasing.md).

For rollback, remove only the new server registration and return to the previous isolated release. Keep all original inputs, receipts and charges. The new distribution does not modify existing audit software.

## Previous release 0.31.0

22 December 2026 · Offline advisory release · Upgrades 0.30.0

Extract into an empty folder and run `python -B verify.py`. On Windows with the Python launcher use `py -3.12 -B verify.py`. The advisor requires no installation or external services. See the [quickstart](QUICKSTART.md) for a first run and the [interface reference](skills/cq-experiment/reference.md) for input contracts.

## What changed

| Priority | Scenario | Effect |
|---|---|---|
| 1 | Unaffordable evidence | [Worth](WORTH-GUIDE.md) separates the theoretical ceiling from the best reachable ceiling. [Batches](BATCH-GUIDE.md) rules out openings that cannot establish a winning vote within budget, even with optimistic replies. |
| 2 | Incorrect cost or evidence at a boundary | The main planner compares weighted values and prices using scaled integers. A strictly positive net gain survives rounding. [Measure](MEASURE-GUIDE.md) uses the same exact comparison of parsed numbers for purchase and replay. |
| 3 | Lost or full evidence histories | A null ledger can no longer restart paid work in the CLI. Plan, replay, acceptance, clarify, discover and reach limit further steps to the remaining evidence capacity. Previously established decisions remain available at capacity. |
| 4 | Avoidable checks | [Allowance](ALLOWANCE-GUIDE.md) considers the supplied allowance while choosing a strategy. [Group](GROUP-GUIDE.md) compares mixed partitions. [Swap](SWAP-GUIDE.md) skips pairs that no complete assignment can support and keeps inferred links provisional. |
| 5 | Large historical comparisons | [Consult](CONSULT-GUIDE.md) handles rational results with thousands of digits, compares scores using a shared denominator and calculates the worst single-source omission directly. |
| 6 | Finding and verifying commands | `--help`, command help, `--catalog`, `--version` and an explicit `plan` alias cover 57 named commands. Only the requested engine and its dependencies are imported. The release includes a [replay example](examples/replay.json) and a [verification runner](verify.py). |

## Reproduced outcomes

- In the [allowance example](guard74/example.json), set `allowance` to 10. Four passing groups cost **84 units**, down from 108. When only the first two groups pass, the new plan can spend all **118** allowed units. The regression test checks every one of the 4,096 assignments of the twelve items. The unchanged example with allowance 16 retains its original results.
- In the six-item [group regression](batch73/test_group.py), the upper bound on expected checks falls from 5.31 to 5.29. The independent forecast falls from 5.2774 to 4.980698. The longest path increases from seven to eight checks, within the supplied cap. This tradeoff matters when worst-case latency dominates.
- In the [one-call learning example](WORTH-GUIDE.md), only a three-call plan has a positive ceiling. The highest affordable ceiling is −1. The value objective keeps the fallback and spends nothing.
- In the [swap example with two failures](SWAP-GUIDE.md), the last nine units can check a feasible correction instead of a pair ruled out by the evidence. A direct pass remains necessary to mark a link confirmed.

These are results under the supplied synthetic models. Service accuracy, actual prices, independence and completeness of the alternatives remain external assumptions. Larger group searches and calibration ordering are heuristic. A remaining option can still fail to resolve the decision.

## Planner timing

The [optional benchmark](benchmark_plan.py) uses 64 worlds, 64 decisions and 64 probes, a two-step horizon and an agreement objective. Each probe forecasts one of 2, 24 or 64 possible labels for each world. The new planner stores the best terminal decision for each previously seen subset and prunes follow-ups whose cost exceeds the best possible gain. To compare versions locally, run `python -B benchmark_plan.py` from this folder, then copy only the benchmark script into a separate 0.30.0 extraction and repeat there with the same interpreter. Timings depend on the machine and input.

## Upgrade notes

1. Preserve the previous folder and the complete external ledger. Extract this archive separately. Existing no-subcommand invocations still use the planner. The combined retry CLI adds `advisory_only`. The standalone retry interface is unchanged.
2. Keep the original contract and receipt chain on paid work. Allowance and four-to-six-item group jobs recognize 0.30.0 histories and retain their original selection policy. New jobs receive a new contract identifier. Swap accepts a paid 0.30.0 prefix and can skip impossible checks thereafter. Switching back to charging for skipped offers within that history is invalid. If an outstanding question has no receipt yet, reconcile it before switching versions.
3. For a fresh request, omit optional evidence fields or send the documented empty list. A null top-level history, observations array, maintenance observation or replay settings object requires review. A null reading inside a documented receipt retains its command-specific meaning. Keep all earlier charges when repairing a request.
4. Send one UTF-8 JSON object with unique keys and finite numbers. Unsupported precision on the planning and measurement commands returns exit 2. Use exact integer counts where applicable. Never round a cap upwards to make an input pass. Review previous decisions close to a numeric boundary using the original measurements.
5. The plugin identifier, offline scope and read-only capability are unchanged. The extension neither performs experiments nor authorizes purchases or changes to a host. To roll back, resume in the earlier folder with a compatible ledger. Reconcile any newer receipts first.

## Verification coverage

The runner checks the SHA-256 inventory, source syntax, JSON files, relative documentation links, all 57 commands across 62 example runs, unit tests and the original 228 behavior checks. Separate negative tests cover malformed input, changed scope and unauthorized evidence fields. Small independent enumerations check planning choices, proofs, costs and replay. No production service, private records, model calls or host installation are required.

The bundled checksums detect changed bytes relative to this copy. They do not authenticate the publisher. Compare the ZIP digest with the separately delivered verification report before using the package. Run verification on a clean extraction. The inventory flags user edits, so keep modified requests outside that directory.
