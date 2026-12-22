"""Optional local MCP transport. No filesystem, shell or network tools."""

import json
import sys
from . import __version__
from .agent import advise_json, details, search


def build_server():
    from mcp.server.mcpserver import MCPServer
    from mcp.types import CallToolResult, TextContent, ToolAnnotations

    server = MCPServer("cq-advisor", version=__version__, log_level="WARNING",
                       instructions="Offline advice only. Search, inspect an example and supply a complete request. Preserve approval requirements.")
    hints = ToolAnnotations(readOnlyHint=True, destructiveHint=False,
                            idempotentHint=True, openWorldHint=False)

    def invoke(fn, *args):
        try:
            result = fn(*args)
            raw = json.dumps(result, allow_nan=False, separators=(",", ":"))
            if len(raw) > 512_000:
                raise ValueError("response exceeds MCP limit. Use the local CLI for full output")
            failed = False
        except (ValueError, RecursionError, TypeError, ArithmeticError, KeyError, IndexError) as err:
            result = dict(advisory_only=True, mode="review", error=str(err)[:512])
            raw, failed = json.dumps(result), True
        return CallToolResult(content=[TextContent(type="text", text=raw)],
                              structuredContent=result, isError=failed)

    @server.tool(annotations=hints)
    def cq_search(query: str, limit: int = 5) -> CallToolResult:
        """Find offline CQ commands by keyword or goal. Try 'next experiment' or 'headroom'. Returns at most 15 matches."""
        return invoke(search, query, limit)

    @server.tool(annotations=hints)
    def cq_describe(command: str, include_guide: bool = False) -> CallToolResult:
        """Inspect one command, input byte limit and ready-to-run request_json example. Set include_guide for details."""
        return invoke(details, command, include_guide)

    @server.tool(annotations=hints)
    def cq_run(command: str, request_json: str, protect: str | None = None) -> CallToolResult:
        """Run an advisory calculation. Supply the original JSON as a string to retain precision. Only retry accepts protect. No actions are executed."""
        return invoke(advise_json, command, request_json, protect)

    return server


def main():
    try:
        server = build_server()
    except ModuleNotFoundError as e:
        if e.name != "mcp":
            raise
        print("Install cq-advisor with the [mcp] extra to run the stdio server.", file=sys.stderr)
        return 2
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    sys.exit(main())
