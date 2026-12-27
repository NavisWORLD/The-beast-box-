"""Bounded QC67 coverage audit. The Onyxx append is the only cursor commit.

One shuffled parity bit per count, not raw shots in acquisition order. The
archive contains unlabelled counts. No attributed per-shot weight effect.
"""
import hashlib
import json
import math
import random
import sys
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


def shadow_ab(chunk):
    """Correct vs shuffled vs zero respark signal, shadow only.

    No weight write and no attributed per-shot effect: this proves the
    archive chunk carries a distinct RECORDED-derived 12D signal under
    the same lane reduction the respark slots use, and that shuffling
    the chunk changes it. Hebbian application stays with the tick
    synapse receipts in training, never claimed here.
    """
    correct = _respark12(chunk)
    shuffled_bytes = bytearray(chunk)
    random.Random(hashlib.sha256(chunk).hexdigest()).shuffle(shuffled_bytes)
    shuffled = _respark12(bytes(shuffled_bytes))
    def norm(v):
        return math.sqrt(sum(x * x for x in v))
    denom = norm(correct) * norm(shuffled)
    cosine = (sum(a * b for a, b in zip(correct, shuffled)) / denom
              if denom else None)
    return {
        "mode": "shadow",
        "applied": False,
        "label": "RECORDED-derived",
        "slots": "42-53",
        "correct_norm": norm(correct),
        "shuffled_norm": norm(shuffled),
        "zero_norm": 0.0,
        "correct_shuffled_cosine": cosine,
        "weight_write": False,
        "note": "signal A/B only; no Hebbian weight effect claimed",
    }


def scan(table, tick, prior=None):
    meta = verify_origin(PROOF.read_bytes())
    if type(tick) is not int or tick < 0:
        raise ValueError("invalid cycle")
    cursor, parent = 0, "genesis"
    if prior is not None:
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
    end = start + size
    ones = sum(x.bit_count() for x in chunk)
    row = dict(schema=SCHEMA, tick=tick, previous=parent, label=dice.DICE_LABEL,
               proof_sha256=PROOF_SHA, table_sha256=dice.TABLE_SHA256,
               archive_file_sha256=dice.ARCHIVE_FILE_SHA256, archive_revision=dice.ARCHIVE_REV,
               provenance=meta["shots_by_class"], unit="shuffled parity bit per recorded count",
               epoch=epoch, start_bit=start * 8, end_bit_exclusive=end * 8,
               chunk_sha256=hashlib.sha256(chunk).hexdigest(), chunk_ones=ones,
               total=dice.TABLE_BITS, processed_this_pass=end * 8,
               unique_processed=min(dice.TABLE_BITS, (cursor + size) * 8),
               remaining_this_pass=(dice.TABLE_BYTES - end) * 8,
               replayed=max(0, (cursor + size - dice.TABLE_BYTES) * 8),
               lifetime_bytes=cursor + size, dropped=0, mode="shadow",
               hebbian_effect=shadow_ab(chunk), raw_shot_order="UNVERIFIED")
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
    return dict(record, recorded_scan=scan(table, tick, prior))


if __name__ == "__main__":
    target, directory, table = map(Path, sys.argv[1:])
    updated = attach(json.loads(target.read_bytes()), directory, table)
    target.write_text(json.dumps(updated, sort_keys=True, allow_nan=False) + "\n")
    print("QC67_SHADOW", json.dumps(updated["recorded_scan"], sort_keys=True))
