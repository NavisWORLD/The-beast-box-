#!/usr/bin/env python3
"""Heartbeat dispatch preflight: pin file versus newest cycle release.

Race found 2026-12-22: heartbeat run 51143145341 dispatched while the
training parent was step 51824 and the pin file still named step 51504,
so the gate bar lagged the parent by one promotion. This preflight
fails the dispatch when the pin cycle is behind the newest cycle
release AND a promotion is plausibly in flight: an open auto-promote
PR, or a cycle release younger than the promotion window. An old
cycle release with no open promotion PR is a held or rejected
candidate, not a race, and training proceeds with a warning. That
bound keeps one rejected candidate from deadlocking the heartbeat
forever. Gate bars, pin and brake are untouched.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

CYCLE_TAG = re.compile(r"zeref-006-cycle-(\d+)-[0-9a-f]+")
PROMOTION_WINDOW_HOURS = 6.0


def pin_cycle(pin: dict) -> int:
    tag = str((pin.get("promotion") or {}).get("release_tag") or "")
    match = CYCLE_TAG.fullmatch(tag)
    return int(match.group(1)) if match else 0


def newest_cycle_release(releases: list) -> tuple[int, dict | None]:
    best_cycle = 0
    best = None
    for release in releases or []:
        match = CYCLE_TAG.fullmatch(str(release.get("tag_name") or ""))
        if match and int(match.group(1)) > best_cycle:
            best_cycle = int(match.group(1))
            best = release
    return best_cycle, best


def _age_hours(release: dict, now: datetime) -> float | None:
    stamp = release.get("created_at") or release.get("published_at")
    if not stamp:
        return None
    try:
        created = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (now - created).total_seconds() / 3600.0


def preflight(pin: dict, releases: list, pulls: list,
              now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    current = pin_cycle(pin)
    newest, release = newest_cycle_release(releases)
    result = {
        "pin_cycle": current,
        "pin_training_steps": pin.get("training_steps"),
        "newest_cycle_release": newest,
        "newest_cycle_tag": (release or {}).get("tag_name"),
        "behind": newest > current,
        "promotion_in_flight": False,
        "ok": True,
    }
    if newest <= current:
        return result
    open_promote = [
        p for p in (pulls or [])
        if "auto-promote" in str(p.get("title") or "")
        or "auto-promote" in str((p.get("head") or {}).get("ref") or "")
    ]
    age = _age_hours(release or {}, now)
    result["newest_cycle_age_hours"] = age
    result["open_auto_promote_prs"] = [p.get("number") for p in open_promote]
    in_flight = bool(open_promote) or (
        age is not None and age < PROMOTION_WINDOW_HOURS)
    result["promotion_in_flight"] = in_flight
    result["ok"] = not in_flight
    return result


def main(argv: list[str]) -> int:
    pin = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    releases = json.loads(Path(argv[2]).read_text(encoding="utf-8"))
    pulls = json.loads(Path(argv[3]).read_text(encoding="utf-8")) \
        if len(argv) > 3 else []
    result = preflight(pin, releases, pulls)
    print("ZEREF_PIN_PREFLIGHT=" + json.dumps(result, sort_keys=True))
    if not result["ok"]:
        print(
            "Pin file is behind the newest cycle release while a "
            "promotion is in flight. Wait for the pin PR to merge, "
            "then dispatch again. Training against a lagging gate "
            "bar is the race this preflight exists to stop.",
            file=sys.stderr)
        return 1
    if result["behind"]:
        print(
            "Warning: pin cycle is behind the newest cycle release "
            "with no promotion in flight. Proceeding; the gate bar "
            "stays the pin.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
