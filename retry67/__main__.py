import json
import sys
from .engine import advise, require
from .protect import protect


def dedup(pairs):
    d = dict(pairs)
    require(len(pairs) == len(d))
    return d


def main():
    try:
        raw = sys.stdin.buffer.read(65537)
        require(len(raw) <= 65536)
        data = json.loads(raw.decode("utf8"), object_pairs_hook=dedup)
        if len(sys.argv) == 3 and sys.argv[1] == "--protect":
            out = protect(data, sys.argv[2])
        else:
            require(len(sys.argv) == 1)
            out = advise(data)
    except (ValueError, TypeError, OverflowError, RecursionError):
        out = dict(
            status="invalid",
            authority=False,
            provisional=True,
            retain_external_charges=True,
        )
    print(json.dumps(out))


if __name__ == "__main__":
    main()
