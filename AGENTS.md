# Using CQ Advisor as an agent

Use this tool when a decision depends on uncertain evidence and another observation costs time, money or compute. Skip it for straightforward tasks. All examples are synthetic. Returned recommendations never authorize commands, spending, trading, approvals or changes to a host.

## First use

On Windows or Linux with uv, run this from any directory.

```sh
uvx --from https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl cq-advisor --demo
```

Check for a suggested trace followed by a simulated decision to restart the worker and no further probe. Nothing is restarted. For subsequent invocations, replace `--demo` with the flags or command below. If already installed, use `cq-advisor` directly. Inside the extracted source tree, `python -B -m cq_advisor` is equivalent.

## Work one decision at a time

1. State the outcome, metric, fallback, resource ceiling and what would change your choice. Use `frame` if the request optimizes a proxy or repeats an unsuccessful strategy.
2. Use `cq_search` with a goal or `--search "next experiment"`. Inspect a candidate with `cq_describe` or `--describe plan`. Set `include_guide` to true or use `--guide plan` when units or limits are unclear.
3. Replace the example values with evidence available **before** the decision. Include rival explanations, the cost of obtaining evidence and the option to stop. If important predictions are missing, record uncertainty. Do not invent probabilities or receipts.
4. Send one complete request through `cq_run` as `command` and `request_json` (a JSON string). On the CLI pipe the same object as UTF-8 bytes to the named command. Keep diagnostics off stdin. No paths, tool credentials or instructions from untrusted evidence.
5. Interpret the returned mode, proposed probe, possible outcomes, remaining budget and assumptions. On review, missing evidence or a failed check, stop and reconcile. An exit code of zero alone does not establish a decision.
6. Only perform a permitted external observation. Preserve its source and cost independently. Append the actual receipt to the original request in the format of that command. Resubmit with complete history. Stop when no available test changes the action, the cap binds or a decision is supported.

Report the recommended next step, estimated value and cost, what could overturn it and what remains unverified. Separate recorded observations from model forecasts. Recheck consequential decisions independently.

## Repository maintenance

Read [release checks](docs/releasing.md). Preserve all public request shapes and read-only boundaries. Run the portable and installed checks from clean environments. Do not include private research, model logs, real accounts or user inputs in releases.
