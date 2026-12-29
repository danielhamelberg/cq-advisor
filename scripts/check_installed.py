"""Exercise an installed distribution outside any checkout using an actual stdio client."""

import argparse
import asyncio
import json
import shutil
import subprocess
import sysconfig
import tempfile

from mcp import Client, StdioServerParameters


def check(ok, note):
    if not ok:
        raise RuntimeError(note)


async def verify(directory, command, args, quick):
    from cq_advisor import __version__
    from cq_advisor.catalog import COMMANDS
    from cq_advisor.agent import bundled, details

    executable = shutil.which("cq-advisor", path=sysconfig.get_path("scripts"))
    check(executable, "missing installed CLI")

    def cli(*flags, raw=""):
        proc = subprocess.run([executable, *flags], input=raw.encode(), capture_output=True,
                              cwd=directory, timeout=60, check=True)
        return json.loads(proc.stdout)

    check(cli("--demo")["decision"] == "restart_worker", "demo")
    index = cli("--catalog")
    check(index["version"] == __version__ and len(index["commands"]) == 57, "inventory")
    endpoint = StdioServerParameters(command=command, args=args, cwd=directory)
    async with Client(endpoint, read_timeout_seconds=90) as client:
        tools = (await client.list_tools()).tools
        check(sorted(t.name for t in tools) == ["cq_describe","cq_run","cq_search"], "MCP discovery")

        async def call(tool, bad=False, **request):
            response = await client.call_tool(tool, request)
            check(response.is_error == bad, (tool, str(response.content)[:350]))
            data = response.structured_content
            check(data and data.get("advisory_only") is True and not data.get("authority"), tool)
            check(json.loads(response.content[0].text) == data, "text/structured output mismatch")
            return data

        result = await call("cq_search",query="paper trading")
        check(result["matches"][0]["command"] == "headroom", "search")
        names = ["plan", "headroom"] if quick else sorted(COMMANDS)
        for name in names:
            spec = await call("cq_describe",command=name,include_guide=True)
            check(spec == details(name,True), name+" resources")
            raw = spec["request_json"]
            expected = cli(name, raw=raw)
            actual = await call("cq_run",command=name,request_json=raw)
            check(actual == expected, name+" parity")
        sample = json.loads(bundled("examples/plan_noisy.json"))
        sample["observations"].append(dict(probe="sample", value="pass", source="demo/pass"))
        raw = json.dumps(sample)
        actual = await call("cq_run", command="plan", request_json=raw)
        check(actual == cli("plan", raw=raw) and actual["posterior"]["clean_with_signal"] == 16 / 21
              and actual["mode"] == "unresolved", "likelihood update")
        for raw in ('{"case":1,"case":2}', '{"observations":null}', '{"case":0.1234567890123456789}'):
            await call("cq_run",bad=True,command="plan",request_json=raw)
        await call("cq_describe",bad=True,command="../LICENSE")
        await call("cq_run",bad=True,command="shell",request_json="{}")
        check((await call("cq_search",query="plan"))["matches"],"recovery")
        print(f"PASS {__version__} installed CLI and MCP stdio, {len(names)} matching commands, 5 negative controls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--server",nargs=argparse.REMAINDER)
    options = parser.parse_args()
    default = shutil.which("cq-advisor-mcp", path=sysconfig.get_path("scripts"))
    argv = options.server or [default]
    check(argv[0], "missing installed server")
    with tempfile.TemporaryDirectory(prefix="cq agent ") as tmp:
        asyncio.run(verify(tmp, argv[0], argv[1:], options.quick))
