"""Zeref's live Rigetti SIMULATED spark as a routing source for the quantum band.

Reads the `latest.json` written by scripts/zeref_spark_loop.py (data-only `zeref-spark` branch, loop
.github/workflows/zeref-spark-loop.yml). Only the last successful simulator counts are used; a tick that
failed does not hide the age of the last good counts (the quantum band goes stale on the routing window
rather than being refreshed with invented numbers). Always labeled SIMULATED. Rows tagged local-sim
are skipped: the runner statevector is a different record and is not a rigetti.sim.qvm count.
"""
from __future__ import annotations

import json
import time
import urllib.request
from typing import Any, Mapping

from .routing import QVM_TARGET, rigetti_source

SPARK_URL = "https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/zeref-spark/zeref/latest.json"
BEAST_ID = "bb-deada969"


def spark_source(latest: Mapping[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """(routing source or None, status). Status always says what the loop is doing, including late/failed."""
    if not isinstance(latest, Mapping) or latest.get("beast_id") != BEAST_ID or latest.get("simulated") is not True:
        return None, {"state": "missing", "reason": "no Zeref spark record"}
    good = latest.get("last_ok")
    status = {"state": "ok" if latest.get("status") == "ok" else "failed", "tick": latest.get("tick"),
              "late": bool(latest.get("late")), "late_by_s": latest.get("late_by_s"),
              "consecutive_failures": latest.get("consecutive_failures"), "label": latest.get("label"),
              "interval_target_s": latest.get("interval_target_s")}
    if not isinstance(good, Mapping):
        return None, {**status, "state": "missing", "reason": "no successful simulator tick yet"}
    record = {"target": latest.get("target", QVM_TARGET), "counts": good.get("counts"), "shots": good.get("shots"),
              "job_id": good.get("job_id")}
    src = rigetti_source(record, float(good["at_epoch"]))
    src["provenance"].update(tick=good.get("tick"), beast_id=BEAST_ID, continues_from=latest.get("continues_from"))
    return src, {**status, "last_ok_tick": good.get("tick")}


def fetch_latest(url: str = SPARK_URL, timeout: float = 4.0) -> dict[str, Any] | None:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
            return json.loads(resp.read(200_000))
    except (OSError, ValueError):
        return None


def age_seconds(latest: Mapping[str, Any] | None, now: float | None = None) -> float | None:
    if not isinstance(latest, Mapping) or not isinstance(latest.get("at_epoch"), (int, float)):
        return None
    return round((time.time() if now is None else now) - float(latest["at_epoch"]), 1)


TICKS_URL = "https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/zeref-spark/zeref/ticks.jsonl"


def parse_ticks(raw: str, limit: int = 400) -> list[dict[str, Any]]:
    """Last `limit` successful spark ticks from JSONL text.

    Failed ticks are skipped, never filled in. A partial first line
    (Range tail) fails JSON parsing and is skipped the same way.
    """
    out = []
    for line in raw.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict) and row.get("beast_id") == BEAST_ID and row.get("simulated") is True \
                and row.get("status") == "ok" and isinstance(row.get("growth_source"), dict):
            g = row["growth_source"]
            # Local runner samples stay on their own chain. This loader feeds Rigetti SIMULATED
            # conditioning only. A local-sim row is not a rigetti.sim.qvm count, tagged or not.
            if row.get("backend") == "local-sim" or g.get("backend") == "local-sim" \
                    or g.get("target") == "local-sim" or g.get("kind") == "local-sim":
                continue
            out.append(row)
    return out[-limit:]


def load_ticks(path_or_url: str, limit: int = 400) -> list[dict[str, Any]]:
    """Last `limit` successful spark ticks (file path or https URL)."""
    try:
        if path_or_url.startswith("https://"):
            with urllib.request.urlopen(path_or_url, timeout=20) as resp:  # noqa: S310 (fixed https URL)
                raw = resp.read(40_000_000).decode("utf-8", "replace")
        else:
            with open(path_or_url, encoding="utf-8") as fh:
                raw = fh.read()
    except OSError:
        return []
    return parse_ticks(raw, limit)


# One tick line is about 1.4 KB; a 600 tick tail is under 1 MB. The
# full ticks.jsonl grows without bound, so consumers fetch a Range
# tail of the producer branch directly instead of waiting on a
# slower transport cycle whose period exceeds the freshness bound.
TAIL_BYTES_PER_TICK = 2048


def fetch_ticks_tail(limit: int = 600, url: str = TICKS_URL,
                     timeout: float = 20.0, opener=None) -> list[dict[str, Any]]:
    """Last `limit` ticks via one HTTP Range request. [] on failure."""
    tail = max(65536, int(limit) * TAIL_BYTES_PER_TICK)
    req = urllib.request.Request(url, headers={"Range": f"bytes=-{tail}"})
    open_fn = opener or urllib.request.urlopen
    try:
        with open_fn(req, timeout=timeout) as resp:  # noqa: S310 (fixed https URL)
            raw = resp.read(tail + 65536).decode("utf-8", "replace")
    except (OSError, ValueError):
        return []
    return parse_ticks(raw, limit)


def fresh_spark_block(now: float | None = None, ticks=None,
                      limit: int = 600) -> dict[str, Any]:
    """Published spark block aged at use time, from the producer tail.

    This is the consumer transport that can actually be fresh: the
    producer ticks every 60 s and the freshness bound is 180 s, while
    the Onyxx cycle that used to carry the block runs every 300 to
    600 s. Stale or absent ticks publish exact zeros labelled STALE
    or ABSENT, never a held last vector.
    """
    from .spark_signal import absent_signal, published_block, spark_signal

    at = time.time() if now is None else float(now)
    rows = list(ticks) if ticks is not None else fetch_ticks_tail(limit)
    if not rows:
        block = published_block(absent_signal(
            "ABSENT", "no spark ticks reachable from the producer tail"))
    else:
        block = published_block(spark_signal(rows, now=at))
    block["source"] = "producer_ticks_tail"
    block["generated_at_epoch"] = at
    return block


def tick_condition54(row: Mapping[str, Any]) -> dict[str, Any]:
    """Route ONE recorded spark tick (SIMULATED) into the 54 numbers (D1-D12 + the 42 band slots).
    Only the quantum band (and the D-slots it feeds) is live; every other slot is masked to exactly 0.0,
    and the receipt says so. Returns {cond54, tally, receipt_sha256}."""
    from .routing import route
    g = row["growth_source"]
    record = {"target": g.get("target", QVM_TARGET), "counts": g.get("counts"), "shots": g.get("shots"),
              "job_id": g.get("job_id")}
    at = float(row["at_epoch"])
    routed = route({"quantum_rigetti": rigetti_source(record, at)}, now=at + 1.0)
    return {"cond54": [float(v) for v in routed["d12"] + routed["d42"]], "tally": routed["tally"],
            "receipt_sha256": routed["receipt_sha256"], "tick": row.get("tick")}
