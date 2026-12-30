"""Publish an exact, licensed round recollection receipt by candidate checkpoint.

A measured comparison is a proxy for previously optimizer-exposed lessons,
not proof of independent recollection or a growth/promotion gate.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from zeref_license_registry import is_approved_study_origin
from zeref_study_recollection import KINDS, score

SCHEMA = "zeref-public-recollection/v1"
HEX64 = re.compile(r"[0-9a-f]{64}\Z")
NUM = re.compile(r"[1-9][0-9]*\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def validate(raw, pin, checkpoint, run, attempt):
    doc = json.loads(raw)
    require(doc.get("schema") == "zeref-round-recollection/v1" and
            doc.get("status") == "measured" and doc.get("report_only") is True and
            doc.get("gate_input") is False and doc.get("selection_input") is False,
            "not a complete report-only measurement")
    require(doc.get("candidate_checkpoint_sha256") == checkpoint and
            doc.get("candidate_training_steps") == pin and doc.get("run_id") == run and
            doc.get("run_attempt") == attempt, "candidate or source run mismatch")
    require(doc.get("route") == "checkpoint_native_engine_door_shape_replay_not_live" and
            all(doc.get(k) == "off" for k in ("teacher", "retrieval", "senses")) and
            doc.get("exposure_status") == "kept_optimizer_draw_receipt" and
            type(doc.get("optimizer_steps")) is int and doc["optimizer_steps"] > 0,
            "missing native and optimizer exposure proof")
    plans = doc["plan"]
    require(0 < len(plans["taught"]) == len(plans["control"]) <= 4,
            "incomplete pairing")
    names = set()
    for group in ("taught", "control"):
        for item in plans[group]:
            require(item["topic"] not in names and
                    is_approved_study_origin(item["origin"], item["license"]),
                    "duplicate topic or nonpublic study source")
            names.add(item["topic"])
            if group == "taught":
                require(item["exposure"] == "round_kept_optimizer_draws" and
                        type(item["kept_applied_draws"]) is int and item["kept_applied_draws"] > 0,
                        "missing actual kept draw")
            else:
                require(item["exposure"] == "heldout_hash_historical_source_and_round_mix_exclusion",
                        "missing control exclusion")
    for role in ("pin", "candidate"):
        for group in ("taught", "control"):
            rows = doc["verbatim"][role][group]
            pairs = [(item, kind) for item in plans[group] for kind in KINDS]
            require(len(rows) == len(pairs), "missing or surplus verbatim rows")
            for i, (row, (item, kind)) in enumerate(zip(rows, pairs)):
                require(row["topic"] == item["topic"] and row["kind"] == kind and
                        row["prompt"] == item["prompts"][kind] and
                        row["reference"] == item["reference"] and
                        row["seed"] == 7301 + 10 * (i // len(KINDS)) + i % len(KINDS) and
                        isinstance(row["reply"], str) and bool(row["reply"].strip()),
                        "verbatim plan mismatch")
                actual = score(item, kind, row["reply"])
                require(all(row[key] == val for key, val in actual.items()) and
                        type(row["hit"]) is bool, "incorrect verbatim score")
            for kind in ("all", *KINDS):
                selected = [r for r in rows if kind == "all" or r["kind"] == kind]
                summary = doc["summary"][role][group][kind]
                hits = sum(r["hit"] is True for r in selected)
                require(all(type(summary[k]) is int for k in ("planned", "scored", "hits")) and
                        summary["planned"] == len(selected) == summary["scored"] and
                        summary["hits"] == hits and type(summary["rate"]) in (int, float) and
                        summary["rate"] == hits / len(selected),
                        "recollection denominator or score mismatch")
    for kind in ("all", *KINDS):
        p_t, p_c, c_t, c_c = [doc["summary"][role][group][kind]["rate"]
                              for role in ("pin", "candidate") for group in ("taught", "control")]
        gap = doc["differences"][kind]
        expected = {"candidate_taught_minus_pin_taught": c_t - p_t,
                    "candidate_taught_minus_control": c_t - c_c,
                    "difference_in_differences": (c_t - c_c) - (p_t - p_c)}
        require(gap == expected, "inconsistent reported differences")
    return doc


def build(raw, *, pin, checkpoint, run, attempt, artifact, artifact_sha, generated_at):
    require(type(pin) is int and pin > 0 and HEX64.fullmatch(checkpoint), "invalid pin")
    require(all(NUM.fullmatch(x) for x in (run, attempt, artifact)) and
            HEX64.fullmatch(artifact_sha), "invalid artifact provenance")
    dt = datetime.fromisoformat(generated_at.replace("Z", "+00:00"))
    require(dt.tzinfo is not None and dt.utcoffset().total_seconds() == 0,
            "timestamp must be UTC")
    text = raw.decode("utf-8")
    validate(text, pin, checkpoint, run, attempt)
    return {"schema": SCHEMA, "pin_step": pin, "checkpoint_sha256": checkpoint,
            "generated_at_utc": generated_at, "workflow_run_id": run,
            "workflow_run_attempt": attempt, "source_artifact_id": artifact,
            "source_artifact_sha256": artifact_sha,
            "raw_receipt_sha256": digest(raw), "raw_receipt_json": text}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("receipt", "approval", "metadata", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    for name in ("run", "attempt", "artifact", "artifact-sha"):
        p.add_argument("--" + name, required=True)
    a = p.parse_args()
    approval, meta = [json.loads(x.read_text()) for x in (a.approval, a.metadata)]
    require(approval.get("approved") is True and
            approval.get("checkpoint_sha256") == meta.get("checkpoint_sha256"),
            "receipt is not for an accepted native checkpoint")
    cp = meta["checkpoint_sha256"]
    doc = build(a.receipt.read_bytes(), pin=meta["training_steps"], checkpoint=cp,
                run=a.run, attempt=a.attempt, artifact=a.artifact,
                artifact_sha=a.artifact_sha.removeprefix("sha256:"),
                generated_at=datetime.now(timezone.utc).isoformat())
    a.out.mkdir(parents=True, exist_ok=True)
    # Refuse overwrite, even for a retry. Repository path is keyed to weight bytes.
    with (a.out / (cp + ".json")).open("x", encoding="utf-8") as out:
        json.dump(doc, out, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        out.write("\n")
    print("PUBLIC_RECOLLECTION_VERIFIED pin=" + str(meta["training_steps"]) + " checkpoint=" + cp)


if __name__ == "__main__":
    main()
