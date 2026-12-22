# CQ Advisor

**Choose the next experiment, or stop when another test costs more than it can teach you.**

CQ Advisor is an offline decision tool for AI agents. Give it competing explanations, predicted observations, costs and a budget. It can rank probes, interpret recorded observations and identify cases where the evidence still leaves several answers. You supply the forecasts and authorize any real action.

## Get a decision in one command

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) once. Paste this same command into Windows PowerShell or a Linux shell. It runs the pinned GitHub wheel in an isolated environment, with no clone or admin access.

```sh
uvx --from https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl cq-advisor --demo
```

The example has two possible causes of a failed order. CQ chooses a trace costing 0.02 over a dump costing 0.09. A simulated miss points to the worker. The advisor stops with 0.08 left and performs no repair. Expect `"simulated": true`, `"decision": "restart_worker"` and `"next_probe": null`.

## Give an agent three tools

For a persistent Codex connection, use this **instead** of the demo command. It adds a local stdio server. Start a new session after registration.

```sh
codex mcp add cq-advisor -- uvx --from "cq-advisor[mcp] @ https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl" cq-advisor-mcp
```

Then ask your agent *Use CQ Advisor to compare two explanations for a failing service. Run the synthetic plan example first and tell me what evidence would change the decision.*

| Tool | When to call it |
| --- | --- |
| `cq_search` | Find a few commands matching a goal such as “budget for verification”. |
| `cq_describe` | Fetch one example request, input size limit and optional guide. |
| `cq_run` | Submit that command and a complete JSON request for an advisory calculation. |

[Agent instructions](AGENTS.md) · [Claude Code, Cursor and Codex setup](docs/clients.md) · [Skill](skills/cq-experiment/SKILL.md) · [Examples](docs/examples.md)

## Use the CLI from any directory

For repeated use, install the pinned command on your user PATH with [uv tool install](https://docs.astral.sh/uv/concepts/tools/).

```sh
uv tool install https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl
```

```sh
cq-advisor --search "next experiment"
cq-advisor --describe plan
cq-advisor --example plan | cq-advisor plan
cq-advisor --guide headroom
cq-advisor --catalog
```

Each of the 57 commands reads one UTF-8 JSON object on stdin and returns JSON. An invalid request returns exit 2 with a review message. Check the returned mode even on success. Use `--demo science`, `--demo operations`, `--demo business` or `--demo paper` to see other inputs and results.

## Operating limits

- The CLI requires Python 3.11+ and has no runtime dependencies. The optional MCP extra installs the official Python SDK. First-time package resolution needs a network connection. After installation, calculations run locally without model calls, accounts, telemetry or a GPU. Your host agent's own data policy still applies.
- A forecast is an assumption. If the true explanation is missing, a confident recommendation can be wrong. Keep the original receipts and verify evidence independently. CQ cannot approve, pay for or perform a test.
- The [portable ZIP](https://github.com/danielhamelberg/cq-advisor/releases/tag/v0.32.0) supports air-gapped calculations after transfer. Extract into an empty directory and run `python -B verify.py`. No original CQ Audit installation is required.

[Quickstart](QUICKSTART.md) · [Command reference](skills/cq-experiment/reference.md) · [Release and verification](docs/releasing.md) · [MIT license](LICENSE)
