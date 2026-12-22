# Connect an agent

The CLI works with shell access alone. MCP adds three tools for clients that can launch a local process. The server uses stdin and stdout, opens no port and needs no API token. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) first. The client must be able to locate `uvx` on PATH. If a GUI cannot, use the absolute path returned by `Get-Command uvx` or `command -v uvx`.

## Codex

Check for an existing connection named `cq-advisor` before adding one. Keep any unrelated registration intact.

```sh
codex mcp add cq-advisor -- uvx --from "cq-advisor[mcp] @ https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl" cq-advisor-mcp
```

Run `codex mcp get cq-advisor --json` to check the stored command. Start a new session and call `cq_search` with query `next experiment`. To disconnect, use `codex mcp remove cq-advisor`. This does not affect CQ Audit Local.

## Claude Code

```sh
claude mcp add --transport stdio cq-advisor -- uvx --from "cq-advisor[mcp] @ https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl" cq-advisor-mcp
```

## Cursor and other stdio clients

Merge this server into your existing MCP configuration. Each array entry is one argument. Do not pass the quotation marks as characters.

```json
{
  "mcpServers": {
    "cq-advisor": {
      "command": "uvx",
      "args": ["--from", "cq-advisor[mcp] @ https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl", "cq-advisor-mcp"]
    }
  }
}
```

If the first launch times out, prefetch dependencies with `uvx --from "cq-advisor[mcp] @ https://github.com/danielhamelberg/cq-advisor/releases/download/v0.32.0/cq_advisor-0.32.0-py3-none-any.whl" cq-advisor --version`. For persistent offline use install the same quoted requirement via `uv tool install` and set the server command to the installed `cq-advisor-mcp` executable with no arguments. Verify the environment before running in an isolated network.

## Test the connection

1. Call `cq_search` with `{"query":"next experiment","limit":3}`.
2. Call `cq_describe` with `{"command":"plan"}`. Inspect the example and its byte limit. For full notes, pass `include_guide: true`.
3. Call `cq_run` with `command` set to `plan` and the returned `request_json` string unchanged. Expect `mode=experiment`, `probe=trace`. The string preserves duplicate keys and decimal precision for validation.
4. On this synthetic example only, append `{"probe":"trace","value":"miss","source":"synthetic/trace#2"}` to the observations, stringify the complete request and submit again. Expect `mode=decide`, `decision=restart_worker`.

Only `retry` supports the optional `protect` argument. Protocol errors or validation failures require correction. A valid tool result can itself request review. The adapter limits serialized replies to 512,000 ASCII bytes before protocol wrapping. Use the local CLI for larger results. No client needs access to a private dataset to run these checks.
