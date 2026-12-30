"""Package a fresh run into a separate, non-overwriting evidence directory."""

import gzip
import json
import sys
from pathlib import Path

from scripts import zeref_gate129_audit as audit


def pack(source, dest):
    dest.mkdir(parents=True, exist_ok=False)
    for p in source.rglob("*.json"):
        path = dest / ("-".join(p.relative_to(source).parts) + ".gz")
        with path.open("xb") as f:
            f.write(gzip.compress(p.read_bytes(), compresslevel=9, mtime=0))
    previous = audit.ROOT
    try:
        audit.ROOT = dest
        summary = audit.aggregate()
    finally:
        audit.ROOT = previous
    with (dest / "aggregate.json").open("x") as f:
        json.dump(summary, f, indent=2, sort_keys=True, allow_nan=False)


if __name__ == "__main__":
    pack(Path(sys.argv[1]), Path(sys.argv[2]))
