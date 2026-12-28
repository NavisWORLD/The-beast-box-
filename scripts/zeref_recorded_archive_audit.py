#!/usr/bin/env python3
"""Independently audit QC67 archive probe evidence and pinned source bytes."""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import gzip
import json
from pathlib import Path

from scripts.zeref_recorded_archive_probe import ARMS, chunks, sha_file
from scripts.zeref_recorded_table import dice
from scripts.zeref_onyxx_publish import digest


def source_audit(path: Path, table: Path) -> dict:
    """Reconstruct published table bytes from canonical count histograms.

    Keep one integer endpoint and parity value per count bucket, not a
    resident 11M-shot list. Reconstruct modular permutation in bounded slabs.
    """
    import numpy as np
    expected_classes = {"measured_quantum_hardware": 7770112,
                        "legacy_unlabelled": 3584000, "classical_simulator": 1024}
    if sha_file(path) != dice.ARCHIVE_FILE_SHA256:
        raise ValueError("archive source hash mismatch")
    counts, records, backends = Counter(), Counter(), Counter()
    offsets, parity = [], []
    pos = 0
    ones = 0
    with path.open("rb") as f:
        for line in f:
            record = json.loads(line)
            cls = record["provider_class"]
            distribution = record["counts"]
            if (cls not in expected_classes or
                    any(len(k) != 5 or set(k) - {"0", "1"}
                        or type(v) is not int or v < 0 for k,v in distribution.items())
                    and cls != "classical_simulator"):
                raise ValueError("malformed or unclassified archive record")
            n = sum(distribution.values())
            if n != record["total_shots"] or n <= 0:
                raise ValueError("invalid archive count total")
            counts[cls] += n
            records[cls] += 1
            backends[str(record["backend"])] += n
            if cls == "classical_simulator":
                continue
            for outcome, v in sorted(distribution.items()):
                pos += v
                bit = outcome.count("1") % 2
                ones += bit*v
                if v:
                    offsets.append(pos)
                    parity.append(bit)
    if dict(counts) != expected_classes or pos != dice.TABLE_BITS or sum(records.values()) != 2776:
        raise ValueError("archive source count disagreement")
    endpoints, values = np.array(offsets, dtype=np.int64), np.array(parity,dtype=np.uint8)
    h = hashlib.sha256()
    carry = np.empty(0, dtype=np.uint8)
    written = 0
    with table.open("rb") as f:
        for start in range(0, 11354129, 131072):
            old = np.arange(start, min(start+131072,11354129),dtype=np.int64)*1000003 % 11354129
            selected = values[np.searchsorted(endpoints, old[old<pos], side="right")]
            data = np.concatenate((carry,selected))
            complete = len(data)//8*8
            carry = data[complete:]
            packed = np.packbits(data[:complete],bitorder="big").tobytes()
            if packed != f.read(len(packed)):
                raise ValueError("reconstructed table byte mismatch")
            h.update(packed)
            written += len(packed)
        if len(carry) or f.read(1) or written != dice.TABLE_BYTES or h.hexdigest() != dice.TABLE_SHA256:
            raise ValueError("reconstructed table tail or hash mismatch")
    if sha_file(path) != dice.ARCHIVE_FILE_SHA256:
        raise ValueError("archive source changed during audit")
    return {"archive_file_sha256": dice.ARCHIVE_FILE_SHA256,
            "classes": dict(counts), "records_by_class": dict(records),
            "backend_counts": dict(backends), "unique_in_table": pos,
            "ones": ones, "table_sha256": h.hexdigest(),
            "table_bytes": written, "byte_mismatches": 0}


def audit(table: Path, checkpoint: Path, directory: Path) -> dict:
    import torch
    from safetensors.torch import load_file
    from scripts.zeref_loop46 import engine, PIN
    import numpy as np
    from rawrphos.architecture.model import tick_synapse_checkpoint_receipt

    s = json.loads((directory/"summary.json").read_bytes())
    journal_path = directory/"journal.jsonl"
    if journal_path.exists():
        journal = journal_path.open
    else:
        journal = lambda mode: gzip.open(directory/"journal.jsonl.gz", mode)
    h = hashlib.sha256()
    with journal("rb") as f:
        for data in iter(lambda: f.read(65536), b""):
            h.update(data)
    if (s["source_checkpoint_sha256"] != PIN or s["table_sha256"] != dice.TABLE_SHA256
            or s["production_transform"] or s["live_weight_write"] or s["optimizer_steps"] or s["ema_steps"]
            or s["journal_sha256"] != h.hexdigest()):
        raise ValueError("wrong archive-probe source or claim")
    cursor, head, n = 0, "genesis", 0
    totals = {arm: {"attempted":0,"applied":0,"absent":0,
                    "spark_intended_total":0.0,"spark_applied_path":0.0,
                    "step_intended_total":0.0,"step_applied_path":0.0} for arm in ARMS}
    with journal("rb") as f:
        for chunk in chunks(table):
            row = json.loads(f.readline())
            seal = row.pop("seal")
            if (digest(row) != seal or row["previous"] != head or row["chunk"] != n or
                    row["start_bit"] != cursor*8 or row["end_bit_exclusive"] != (cursor+len(chunk))*8
                    or row["chunk_sha256"] != hashlib.sha256(chunk).hexdigest()
                    or row["chunk_ones"] != sum(b.bit_count() for b in chunk)
                    or set(row["arms"]) != set(ARMS)):
                raise ValueError("journal chain or table chunk mismatch")
            bits = np.unpackbits(np.frombuffer(chunk,dtype=np.uint8), bitorder="little").reshape(8,-1)
            lanes = [[0.0]*24 + [float((2*int(b[i::12].sum())-len(b[i::12]))/len(b[i::12])) if len(b[i::12]) else 0.0 for i in range(12)] for b in bits]
            for arm in ARMS:
                pre = lanes if arm == "correct" else lanes[1:]+lanes[:1] if arm == "shuffled" else [[0.0]*36]*8
                if digest({"pre":pre}) != row["arms"][arm]["pre_sha256"]:
                    raise ValueError("journal archive transform mismatch")
                receipt = row["arms"][arm]["tick_receipt"]
                if receipt["dropped_rows"] or receipt["step_columns_54_61_delta_norm"]:
                    raise ValueError("unexpected dropped rows or step band write")
                if arm == "zero" and receipt["applied"]:
                    raise ValueError("zero arm wrote weights")
                if receipt["applied_delta_norm"] > receipt["delta_norm_cap"]:
                    raise ValueError("per-update cap overspent")
                t = totals[arm]; t["attempted"] += 1
                t["applied" if receipt["applied"] else "absent"] += 1
                t["spark_intended_total"] += receipt["spark_columns_18_53_intended_delta_norm"]
                t["spark_applied_path"] += receipt["spark_columns_18_53_delta_norm"]
                t["step_intended_total"] += receipt["step_columns_54_61_intended_delta_norm"]
                t["step_applied_path"] += receipt["step_columns_54_61_delta_norm"]
                if t["spark_applied_path"] > receipt["round_path_cap"]:
                    raise ValueError("round path cap overspent")
            cursor += len(chunk); n += 1; head = seal
        if f.read(1):
            raise ValueError("unscored journal rows")
    if (head != s["journal_head"] or n != s["chunks"] or cursor*8 != s["unique_processed_each_arm"]
            or s["dropped"] or n == 0):
        raise ValueError("summary count mismatch")
    if sha_file(checkpoint/"model.safetensors") != PIN:
        raise ValueError("pinned checkpoint hash mismatch")
    m = engine(checkpoint).model
    w = m.cond_in.weight
    baseline = w.detach().clone()
    arms = {}
    for arm in ARMS:
        a = s["arms"][arm]
        for key,value in totals[arm].items():
            if abs(value - a[key]) > 1e-12:
                raise ValueError("summary accumulator mismatch")
        path = directory/(arm+"-cond-in.safetensors")
        if sha_file(path) != a["tensor_sha256"]:
            raise ValueError("saved tensor file hash mismatch")
        t = load_file(str(path),device="cpu")["cond_in.weight"]
        delta = t.double()-baseline.double()
        if delta[:,:18].count_nonzero() or delta[:,54:].count_nonzero():
            raise ValueError("non-spark columns changed")
        if arm == "zero" and delta.count_nonzero():
            raise ValueError("zero arm persisted a change")
        if abs(float(delta[:,42:54].norm()) - a["total_archive_slots_delta"]) > 1e-12:
            raise ValueError("persisted archive-band displacement mismatch")
        with torch.no_grad(): w.copy_(t)
        r = tick_synapse_checkpoint_receipt(m, baseline,a["checkpoint"]["weights_sha256"])
        if r != a["restored"]:
            raise ValueError("restored tensor receipt mismatch")
        arms[arm] = t
    delta = arms["correct"].double()-arms["shuffled"].double()
    if (abs(float(delta[:,42:54].norm()) - s["correct_shuffled_archive_delta_norm"]) > 1e-12 or
            abs(float(delta[:,18:42].norm()) - s["correct_shuffled_other_spark_delta_norm"]) > 1e-12):
        raise ValueError("correct/shuffled tensor difference mismatch")
    with torch.no_grad(): w.copy_(baseline)
    return {"journal_verified": True, "journal_head": head, "chunks":n,
            "unique_processed_each_arm":cursor*8, "dropped":0,
            "verified_tensors":len(arms), "summary_totals":totals,
            "source_checkpoint_sha256": PIN,
            "correct_shuffled_archive_delta_norm":float(delta[:,42:54].norm())}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--table",type=Path,required=True)
    p.add_argument("--archive",type=Path,required=True)
    p.add_argument("--checkpoint",type=Path,required=True)
    p.add_argument("--directory",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps({"source":source_audit(a.archive,a.table),
                      "probe":audit(a.table,a.checkpoint,a.directory)},indent=2,sort_keys=True))


if __name__ == "__main__":
    main()
