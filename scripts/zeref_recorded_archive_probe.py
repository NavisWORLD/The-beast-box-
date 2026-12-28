#!/usr/bin/env python3
"""Offline QC67 archive-to-native Hebbian A/B, no production writes.

The table represents shuffled parity bits from historical count histograms,
not acquisition-ordered shots. It has mixed verified hardware and legacy
unverified lineage. This probe is a separate audit transform, not the
production respark producer and never a new measurement. The only modified
weights are disposable, hash-pinned checkpoint copies. No optimizer, EMA,
retrieval, teacher, QPU or external service is involved in the A/B.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from pathlib import Path
from typing import Iterator

from scripts.zeref_recorded_scan import CHUNK, _respark12
from scripts.zeref_recorded_table import PROOF, PROOF_SHA, dice, verify_origin
from scripts.zeref_onyxx_publish import digest

ARMS = ("correct", "shuffled", "zero")
ROWS = 8
TOKENS = 16
TRANSFORM = "archive-mixed-parity-lane-mean-audit/v1"


def chunks(path: Path) -> Iterator[bytes]:
    """Hash-verify the entire fixed-size input while streaming bounded chunks."""
    h = hashlib.sha256()
    count = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            count += len(chunk)
            if count > dice.TABLE_BYTES:
                raise ValueError("recorded table length")
            h.update(chunk)
            yield chunk
    if count != dice.TABLE_BYTES or h.hexdigest() != dice.TABLE_SHA256:
        raise ValueError("recorded table verification failed")


def lane_rows(chunk: bytes) -> list[list[float]]:
    """Every byte belongs to exactly one contiguous row; all parity bits used."""
    if len(chunk) < ROWS or len(chunk) % ROWS:
        raise ValueError("archive chunk cannot be evenly partitioned")
    width = len(chunk) // ROWS
    return [_respark12(chunk[i:i + width]) for i in range(0, len(chunk), width)]


def pre_rows(chunk: bytes, arm: str) -> list[list[float]]:
    """Shuffled arm rotates rows, preserving exact marginals and decay opportunity."""
    rows = lane_rows(chunk)
    if arm == "shuffled":
        rows = rows[1:] + rows[:1]
    elif arm == "zero":
        rows = [[0.0] * 12 for _ in rows]
    elif arm != "correct":
        raise ValueError("unknown A/B arm")
    return [[0.0] * 24 + row for row in rows]


def sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for raw in iter(lambda: f.read(65536), b""):
            h.update(raw)
    return h.hexdigest()


def run(table: Path, checkpoint: Path, out: Path) -> dict:
    import torch
    from safetensors.torch import load_file, save_file
    from scripts.zeref_loop46 import engine, PIN
    from rawrphos.architecture.model import tick_synapse_update, tick_synapse_checkpoint_receipt

    proof = verify_origin(PROOF.read_bytes())
    # Fail closed before loading or writing any output.
    for _ in chunks(table):
        pass
    e = engine(checkpoint)
    model = e.model
    weight = model.cond_in.weight
    if weight.shape[1] != 62:
        raise ValueError("expected native cond62")
    original = weight.detach().clone()
    checkpoint_file = checkpoint / "model.safetensors"
    source_sha_before = sha_file(checkpoint_file)
    if source_sha_before != PIN:
        raise ValueError("source checkpoint does not match pin")
    out.mkdir(parents=True, exist_ok=False)
    states = {name: {} for name in ARMS}
    weights = {name: original.clone() for name in ARMS}
    stats = {name: {"attempted": 0, "applied": 0, "absent": 0,
                    "spark_intended_total": 0.0, "spark_applied_path": 0.0,
                    "step_intended_total": 0.0, "step_applied_path": 0.0}
             for name in ARMS}
    # Matched synthetic token IDs are only a native post-activity fixture.
    # No text examples or evaluation targets are learned or scored.
    vocab = e.tokenizer.vocab_size
    count = 0
    cursor = 0
    journal_head = "genesis"
    started = time.perf_counter()
    with (out / "journal.jsonl").open("x", encoding="utf-8") as journal, torch.no_grad():
        for chunk in chunks(table):
            # Eight deterministic different token rows; exact same posts in each arm.
            ids = (torch.arange(ROWS * TOKENS).reshape(ROWS, TOKENS)
                   + count * ROWS * TOKENS) % vocab
            posts = model.token(ids).detach().mean(1)
            row = {"chunk": count, "start_bit": cursor * 8,
                   "end_bit_exclusive": (cursor + len(chunk)) * 8,
                   "chunk_sha256": hashlib.sha256(chunk).hexdigest(),
                   "chunk_ones": sum(x.bit_count() for x in chunk),
                   "previous": journal_head, "arms": {}}
            for arm in ARMS:
                weight.copy_(weights[arm])
                pre = pre_rows(chunk, arm)
                prior = weight.detach().clone()
                receipt = tick_synapse_update(
                    model, pre, torch.zeros(ROWS, 8), posts,
                    trace_state=states[arm], tick_id=f"archive-probe-{count}",
                    learning_event=True)
                delta = weight.double() - prior.double()
                spark_delta = float(delta[:,18:54].norm())
                step_delta = float(delta[:,54:62].norm())
                if (abs(spark_delta - receipt["spark_columns_18_53_delta_norm"]) > 1e-12
                        or abs(step_delta - receipt["step_columns_54_61_delta_norm"]) > 1e-12
                        or bool(delta[:,:18].count_nonzero()) or step_delta):
                    raise ValueError("receipt disagrees with actual destination tensor")
                stats[arm]["attempted"] += 1
                stats[arm]["applied" if receipt["applied"] else "absent"] += 1
                stats[arm]["spark_intended_total"] += receipt["spark_columns_18_53_intended_delta_norm"]
                stats[arm]["spark_applied_path"] += spark_delta
                stats[arm]["step_intended_total"] += receipt["step_columns_54_61_intended_delta_norm"]
                stats[arm]["step_applied_path"] += step_delta
                weights[arm] = weight.detach().clone()
                row["arms"][arm] = {"pre_sha256": digest({"pre": pre}),
                    "tick_receipt": receipt,
                    "measured_archive_slots_delta": float(delta[:,42:54].norm()),
                    "measured_other_spark_slots_delta": float(delta[:,18:42].norm())}
            # Append only to the disposable evidence journal, never live ledgers.
            journal_head = digest(row)
            journal.write(json.dumps(dict(row, seal=journal_head), sort_keys=True,
                                     allow_nan=False) + "\n")
            cursor += len(chunk)
            count += 1
        if cursor != dice.TABLE_BYTES:
            raise ValueError("incomplete archive probe")
        if not torch.equal(weights["zero"], original):
            raise ValueError("absent archive input wrote weights")
        for arm in ARMS:
            weight.copy_(weights[arm])
            expected = tick_synapse_checkpoint_receipt(model, original)
            path = out / (arm + "-cond-in.safetensors")
            save_file({"cond_in.weight": weights[arm].cpu().contiguous()}, str(path))
            # Verify actual destination-dtype restore into the original model.
            weight.copy_(original)
            weight.copy_(load_file(str(path),device="cpu")["cond_in.weight"])
            restored = tick_synapse_checkpoint_receipt(model, original,
                                                       expected["weights_sha256"])
            stats[arm].update(
                checkpoint=expected, restored=restored, tensor_sha256=sha_file(path),
                total_archive_slots_delta=float((weights[arm][:,42:54].double()
                                                 - original[:,42:54].double()).norm()),
                other_spark_slots_delta=float((weights[arm][:,18:42].double()
                                               - original[:,18:42].double()).norm()))
        weight.copy_(original)
        if not torch.equal(weight, original):
            raise ValueError("failed to restore source model")
    source_sha_after = sha_file(checkpoint_file)
    if source_sha_before != source_sha_after:
        raise ValueError("source checkpoint changed")
    diff = weights["correct"].double() - weights["shuffled"].double()
    elapsed = time.perf_counter() - started
    summary = {"schema": "zeref-qc67-archive-hebbian-probe/v1", "mode": "offline_disposable",
        "source_checkpoint_sha256": PIN, "source_checkpoint_unchanged": True,
        "table_sha256": dice.TABLE_SHA256, "proof_sha256": PROOF_SHA,
        "lineage": proof["shots_by_class"], "raw_shot_order": "UNVERIFIED",
        "label": "DERIVED from mixed RECORDED and UNVERIFIED archive parity counts",
        "transform": TRANSFORM, "production_transform": False, "live_weight_write": False,
        "architecture": e.info()["architecture"], "chunks": count,
        "unique_processed_each_arm": cursor*8, "dropped": 0, "batch_rows": ROWS,
        "synthetic_post_fixture": True, "optimizer_steps": 0, "ema_steps": 0,
        "journal_head": journal_head, "journal_sha256": sha_file(out / "journal.jsonl"),
        "seconds": elapsed, "parity_counts_per_second_each_arm": cursor*8/elapsed,
        "correct_shuffled_archive_delta_norm": float(diff[:,42:54].norm()),
        "correct_shuffled_other_spark_delta_norm": float(diff[:,18:42].norm()),
        "arms": stats}
    with (out / "summary.json").open("x", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, sort_keys=True, allow_nan=False)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--table", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.table, args.checkpoint, args.out), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
