#!/usr/bin/env python3
"""Select the latest valid, unconsumed self-study event for the Onyxx layer."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from zeref_onyxx_layer import select_latest_study_event


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", required=True)
    parser.add_argument("--state", required=True)
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)

    state_path = Path(args.state)
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    last_id = ((state.get("onyxx") or {}).get("study_event_last_id")
               if isinstance(state, dict) else None)
    event = select_latest_study_event(args.ledger, last_id=last_id)
    out = Path(args.out)
    if event is None:
        out.unlink(missing_ok=True)
        print("ZEREF_ONYXX_STUDY_EVENT=none; heartbeat mode")
        return 0
    out.write_text(json.dumps(event, sort_keys=True) + "\n", encoding="utf-8")
    print("ZEREF_ONYXX_STUDY_EVENT=selected id=" + event["id"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
