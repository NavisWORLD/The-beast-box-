"""Bounded QC67 coverage audit. The Onyxx append is the only cursor commit.

One shuffled parity bit per count, not raw shots in acquisition order. The
archive contains unlabelled counts. No attributed per-shot weight effect.
"""
import hashlib
import json
import math
import random
import sys
import time
from datetime import datetime
from pathlib import Path

from scripts.zeref_onyxx_publish import digest
from scripts.zeref_recorded_table import PROOF, PROOF_SHA, dice, verify_origin

CHUNK = 16384
SCHEMA = "qc67-coverage/v1"


def _respark12(chunk):
    """12 lane means of signed parity bits, each in [-1, 1]."""
    lanes = [0] * 12
    counts = [0] * 12
    for i, byte in enumerate(chunk):
        for bit in range(8):
            lane = (i * 8 + bit) % 12
            lanes[lane] += 1 if (byte >> bit) & 1 else -1
            counts[lane] += 1
    return [lanes[i] / counts[i] if counts[i] else 0.0 for i in range(12)]


def shadow_ab(chunk, shuffles=32):
    """Correct vs bit-shuffled null vs zero, shadow only.

    The reduction is lane_mean_mod12_shadow, an audit reduction of
    this chunk. It is not the production spark transform and does
    not prove a slot signal or Hebbian effect. Thirty-two seeded bit
    shuffles give a null distribution for norm and cosine. No weight
    write is claimed here.
    """
    correct = _respark12(chunk)
    bits = bytearray()
    for byte in chunk:
        bits.extend((byte >> bit) & 1 for bit in range(8))
    rng = random.Random(hashlib.sha256(chunk).hexdigest())

    def norm(v):
        return math.sqrt(sum(x * x for x in v))

    correct_norm = norm(correct)
    shuffled_norms = []
    cosines = []
    first_shuffled = None
    for _ in range(max(1, int(shuffles))):
        shuffled_bits = bytearray(bits)
        rng.shuffle(shuffled_bits)
        lanes = [0] * 12
        counts = [0] * 12
        for i, bit in enumerate(shuffled_bits):
            lane = i % 12
            lanes[lane] += 1 if bit else -1
            counts[lane] += 1
        shuffled = [lanes[i] / counts[i] if counts[i] else 0.0
                    for i in range(12)]
        if first_shuffled is None:
            first_shuffled = shuffled
        shuffled_norm = norm(shuffled)
        shuffled_norms.append(shuffled_norm)
        denom = correct_norm * shuffled_norm
        if denom:
            cosines.append(
                sum(a * b for a, b in zip(correct, shuffled)) / denom)
    denom = correct_norm * norm(first_shuffled)
    cosine = (sum(a * b for a, b in zip(correct, first_shuffled)) / denom
              if denom else None)
    return {
        "mode": "shadow",
        "applied": False,
        "label": "RECORDED-derived",
        "slots": "42-53",
        "reduction": "lane_mean_mod12_shadow",
        "production_transform": False,
        "correct_norm": correct_norm,
        "shuffled_norm": norm(first_shuffled),
        "shuffle_count": len(shuffled_norms),
        "shuffled_norm_mean": sum(shuffled_norms) / len(shuffled_norms),
        "shuffled_norm_max": max(shuffled_norms),
        "correct_norm_rank_among_shuffles": 1 + sum(
            1 for value in shuffled_norms if value >= correct_norm),
        "cosine_mean": sum(cosines) / len(cosines) if cosines else None,
        "zero_norm": 0.0,
        "correct_shuffled_cosine": cosine,
        "weight_write": False,
        "note": "shadow lane-mean A/B only; no production slot signal "
                "or Hebbian weight effect claimed",
    }


def _elapsed_ns(start, end):
    """Monotonic process wall duration; do not manufacture rates at zero time."""
    if type(start) is not int or type(end) is not int or end <= start:
        return None
    return end - start


def _rate(count, elapsed_ns):
    return None if elapsed_ns is None else count * 1_000_000_000 / elapsed_ns


def _cycle_interval(previous_time, current_time, previous_tick, current_tick, chunk_bits):
    """Counts committed between source-cycle UTC stamps, not CPU throughput."""
    try:
        if not isinstance(previous_time, str) or not isinstance(current_time, str):
            return None
        before = datetime.fromisoformat(previous_time.replace("Z", "+00:00"))
        after = datetime.fromisoformat(current_time.replace("Z", "+00:00"))
        if before.tzinfo is None or after.tzinfo is None:
            return None
        elapsed_s = (after - before).total_seconds()
        if elapsed_s <= 0 or previous_tick >= current_tick:
            return None
        return {"previous_tick": previous_tick, "current_tick": current_tick,
                "previous_generated_at_utc": previous_time,
                "current_generated_at_utc": current_time,
                "elapsed_s": elapsed_s, "committed_chunk_bits": chunk_bits,
                "counts_per_second": chunk_bits / elapsed_s,
                "semantics": "one newly committed scan chunk per source-cycle UTC interval"}
    except (TypeError, ValueError, OverflowError):
        return None


def scan(table, tick, prior=None, *, previous_generated_at_utc=None,
         generated_at_utc=None):
    started = time.perf_counter_ns()
    meta = verify_origin(PROOF.read_bytes())
    if type(tick) is not int or tick < 0:
        raise ValueError("invalid cycle")
    cursor, parent = 0, "genesis"
    if prior is not None:
        if not isinstance(prior, dict):
            raise ValueError("invalid cursor parent")
        required = {"seal", "table_sha256", "proof_sha256", "schema",
                    "tick", "lifetime_bytes"}
        if not required.issubset(prior):
            raise ValueError("invalid cursor parent fields")
        if type(prior["tick"]) is not int or type(
                prior["lifetime_bytes"]) is not int:
            raise ValueError("invalid cursor parent types")
        fields = dict(prior)
        parent = fields.pop("seal")
        if (digest(fields) != parent or fields["table_sha256"] != dice.TABLE_SHA256
                or fields["proof_sha256"] != PROOF_SHA or fields["schema"] != SCHEMA
                or fields["tick"] >= tick):
            raise ValueError("wrong cursor parent, table, or tick")
        cursor = fields["lifetime_bytes"]
        if type(cursor) is not int or cursor <= 0:
            raise ValueError("invalid cursor")
    epoch, start = divmod(cursor, dice.TABLE_BYTES)
    if start % CHUNK:
        raise ValueError("unaligned checkpoint")
    size = min(CHUNK, dice.TABLE_BYTES - start)
    if table.stat().st_size != dice.TABLE_BYTES:
        raise ValueError("recorded table length")
    h = hashlib.sha256()
    chunk = None
    table_started = time.perf_counter_ns()
    with table.open("rb") as stream:
        while True:
            at = stream.tell()
            data = stream.read(CHUNK)
            if not data:
                break
            h.update(data)
            if at == start:
                chunk = data
    if h.hexdigest() != dice.TABLE_SHA256 or chunk is None or len(chunk) != size:
        raise ValueError("recorded table verification failed")
    table_finished = time.perf_counter_ns()
    end = start + size
    ones = sum(x.bit_count() for x in chunk)
    shadow_started = time.perf_counter_ns()
    effect = shadow_ab(chunk)
    finished = time.perf_counter_ns()
    scan_elapsed = _elapsed_ns(started, finished)
    table_elapsed = _elapsed_ns(table_started, table_finished)
    shadow_elapsed = _elapsed_ns(shadow_started, finished)
    throughput = {
        "schema": "qc67-scan-timing/v1",
        "clock": "time.perf_counter_ns",
        "scope": "local scanner wall time, excludes ledger publish and workflow queue",
        "scan_elapsed_ns": scan_elapsed,
        "chunk_counts_per_second": _rate(size * 8, scan_elapsed),
        "table_verify_elapsed_ns": table_elapsed,
        "table_verified_bytes": dice.TABLE_BYTES,
        "table_verify_bytes_per_second": _rate(dice.TABLE_BYTES, table_elapsed),
        "shadow_ab_elapsed_ns": shadow_elapsed,
        "shadow_ab_chunk_counts_per_second": _rate(size * 8, shadow_elapsed),
        "cycle_interval": (_cycle_interval(previous_generated_at_utc, generated_at_utc,
                                           prior["tick"], tick, size * 8)
                           if prior is not None else None),
    }
    row = dict(schema=SCHEMA, tick=tick, previous=parent, label=dice.DICE_LABEL,
               proof_sha256=PROOF_SHA, table_sha256=dice.TABLE_SHA256,
               archive_file_sha256=dice.ARCHIVE_FILE_SHA256, archive_revision=dice.ARCHIVE_REV,
               provenance=meta["shots_by_class"], unit="shuffled parity bit per recorded count",
               epoch=epoch, start_bit=start * 8, end_bit_exclusive=end * 8,
               chunk_sha256=hashlib.sha256(chunk).hexdigest(), chunk_ones=ones,
               total=dice.TABLE_BITS, processed_this_pass=end * 8,
               chunk_bits=size * 8,
               unique_processed=min(dice.TABLE_BITS, (cursor + size) * 8),
               remaining_this_pass=(dice.TABLE_BYTES - end) * 8,
               replayed=max(0, (cursor + size - dice.TABLE_BYTES) * 8),
               lifetime_bytes=cursor + size, dropped=0, mode="shadow",
               hebbian_effect=effect, raw_shot_order="UNVERIFIED",
               throughput=throughput)
    return dict(row, seal=digest(row))


def attach(record, directory, table):
    latest = json.loads((directory / "onyxx-latest.json").read_bytes())
    manifest = json.loads((directory / "onyxx-ledger-manifest.json").read_bytes())
    if digest(latest) != manifest["head_hash"]:
        raise ValueError("unverified Onyxx head")
    tick = record["tick"]
    if tick == latest["tick"]:
        if record["chain_head"] != latest["chain_head"] or "recorded_scan" not in latest:
            raise ValueError("duplicate without matching parent")
        # Full content equality is enforced by zeref_onyxx_publish.publish.
        return dict(record, recorded_scan=latest["recorded_scan"])
    if tick < latest["tick"]:
        raise ValueError("older Onyxx tick")
    prior = latest.get("recorded_scan")
    if "recorded_scan" in latest and (not prior or prior["tick"] != latest["tick"]):
        raise ValueError("lost cursor")
    return dict(record, recorded_scan=scan(
        table, tick, prior,
        previous_generated_at_utc=latest.get("generated_at_utc"),
        generated_at_utc=record.get("generated_at_utc")))


if __name__ == "__main__":
    target, directory, table = map(Path, sys.argv[1:])
    updated = attach(json.loads(target.read_bytes()), directory, table)
    target.write_text(json.dumps(updated, sort_keys=True, allow_nan=False) + "\n")
    print("QC67_SHADOW", json.dumps(updated["recorded_scan"], sort_keys=True))
