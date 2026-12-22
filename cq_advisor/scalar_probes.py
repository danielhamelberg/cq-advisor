"""Create a reviewable, target-independent scalar probe request from the frozen source catalog."""

from pathlib import Path
import json


def make(goals):
    base = Path(__file__).parent
    points = json.loads((base / "scalars.json").read_bytes())
    if type(goals) is not list or not goals or not set(goals) <= set(points["goals"]):
        raise ValueError("use scalar method names from the guide")
    return dict(
        version=1,
        scope="example.text.migration.v1",
        reviewed=False,
        limit=8,
        explore=True,
        goals=goals,
        probes=[
            dict(
                id=f"u{r['n']:06x}",
                forecasts={k: v for k, v in r["forecast"].items() if k in goals},
            )
            for r in points["rows"]
        ],
        observations=[],
    )


if __name__ == "__main__":
    import sys

    print(json.dumps(make(sys.argv[1:]), indent=2))
