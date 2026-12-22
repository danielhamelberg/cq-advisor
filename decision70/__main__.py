"""Offline JSON input and output only."""

import json
import sys
from .advisor import advise
from .engine import require


def distinct(items):
    result = dict(items)
    require(len(result) == len(items))
    return result


def main():
    try:
        require(__debug__ and len(sys.argv) == 1)
        raw = sys.stdin.buffer.read(262145)
        require(len(raw) <= 262144)
        d = json.loads(raw, object_pairs_hook=distinct)
        r = advise(d)
    except (ValueError, TypeError, RecursionError):
        print(
            json.dumps(
                dict(
                    authority=False,
                    advisory_only=True,
                    mode="review",
                    decision=None,
                    next=None,
                    reason="malformed_or_unsupported",
                )
            )
        )
        return 2
    print(json.dumps(r, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
