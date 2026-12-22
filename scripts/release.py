"""Inventory tracked files or create a deterministic portable archive after verification."""

from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
SUMS = ROOT / "SHA256SUMS"
VERSION = json.loads((ROOT / ".codex-plugin/plugin.json").read_bytes())["version"]


def check(value, detail):
    if not value:
        raise ValueError(detail)


def digest(data):
    return sha256(data).hexdigest()


def refresh():
    # Require explicit staging. A local cache or private working file must never
    # become a release artifact just because it is present in the checkout.
    files = subprocess.check_output(["git", "ls-files", "-z"], cwd=ROOT).decode().split("\0")
    lines = []
    for key in sorted(k for k in files if k and k != SUMS.name):
        path = ROOT / key
        check(path.is_file() and path.resolve() == path, key)
        check(re.fullmatch(r"[a-zA-Z0-9_./-]+",key) and ".." not in key, key)
        data = path.read_bytes()
        check(b"\r" not in data and b"\0" not in data, "expected LF text in " + key)
        lines.append(f"{digest(data)}  {key}\n")
    SUMS.write_text("".join(lines),encoding="utf-8",newline="\n")


def archive(destination):
    wheel = destination / f"cq_advisor-{VERSION}-py3-none-any.whl"
    source = destination / f"cq_advisor-{VERSION}.tar.gz"
    portable = destination / f"CQ-Advisor-{VERSION}.zip"
    files = {}
    for entry in SUMS.read_text(encoding="utf-8").splitlines():
        expected, key = entry.split("  ",1)
        path = ROOT / key
        check(path.resolve() == path and path.is_relative_to(ROOT) and ".." not in path.parts, key)
        data = path.read_bytes()
        check(digest(data)==expected, key)
        files[key] = data
    files[SUMS.name] = SUMS.read_bytes()
    with ZipFile(wheel) as z:
        check(z.testzip() is None, "corrupt wheel")
        for key in z.namelist():
            if ".dist-info/" in key:
                continue
            original = key.removeprefix("cq_advisor/_assets/")
            check(z.read(key) == files[original],key)
        check("cq_advisor/mcp_server.py" in z.namelist(), "missing server")
    with ZipFile(portable,"x") as z:
        for key, blob in sorted(files.items()):
            item = ZipInfo(key, (2026,1,1,0,0,0))
            item.create_system = 3
            item.external_attr = 0o100644 << 16
            z.writestr(item,blob,compress_type=ZIP_DEFLATED)
    with ZipFile(portable) as z:
        check(z.testzip() is None and len(z.namelist()) == len(files), "archive")
    lines = [f"{digest(p.read_bytes())}  {p.name}\n" for p in (wheel,source,portable)]
    (destination / "SHA256SUMS.txt").write_text("".join(lines),encoding="utf8",newline="\n")
    print("".join(lines),end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--inventory",action="store_true")
    group.add_argument("--archive",type=Path)
    args = parser.parse_args()
    if args.inventory:
        refresh()
    else:
        archive(args.archive.resolve())
