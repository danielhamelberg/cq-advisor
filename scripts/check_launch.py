"""Smoke-test the documented uvx command, including a cached offline run."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile


def main(location):
    if location.startswith("https://"):
        url = location
    else:
        url = Path(location).resolve(strict=True).as_uri()
    with tempfile.TemporaryDirectory(prefix="cq launch ") as tmp:
        for opts in ([],["--offline"]):
            trial = subprocess.run(["uvx",*opts,"--from",url,"cq-advisor","--demo"],
                                   capture_output=True, cwd=tmp,timeout=150)
            if trial.returncode:
                raise RuntimeError(trial.stderr.decode(errors="replace")[-2000:])
            result = json.loads(trial.stdout)
            if not (result["simulated"] and result["probe"]=="trace" and
                    result["decision"]=="restart_worker" and result["next_probe"] is None):
                raise ValueError("unexpected demonstration")
        print("PASS uvx demo and cached --offline replay")


if __name__=="__main__":
    main(sys.argv[1])
