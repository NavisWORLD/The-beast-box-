#!/usr/bin/env python3
"""Join immutable public TAUGHT study rows into the existing 006 chat mix.

No branch writes, no training dispatch, no evaluation text in the output.
A failed transport or missing/malformed screen adds nothing; the existing
round can continue without this optional data lane.
"""
from __future__ import annotations

import argparse
import ast
import os
import tempfile
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

from zeref_self_study import Screen, _screen_literal_sources
from zeref_self_study_training import validate_self_study_row
from zeref_study_quality import topic_from_prompt, topic_from_answer, _SECRET
from zeref_training_recipe import row_fresh_weight

COPY_SOURCE = "zeref-self-study-taught-corrective-copy"
MAX_NEW_ROWS = 128
SHA = re.compile(r"[0-9a-f]{64}")
OID = re.compile(r"[0-9a-f]{40}")


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical(row) -> bytes:
    return json.dumps(row, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def normalize(text: str) -> str:
    # Same Unicode normalization as the owner-held oracle hash screen.
    return " ".join("".join(c if c.isalnum() or c.isspace() else " " for c in text.lower()).split())


def prompt(row: dict) -> str:
    return str(row.get("user") or row.get("prompt") or "").strip()


def answer(row: dict) -> str:
    return str(row.get("assistant") or "").strip()


def read_rows(raw: bytes) -> list[tuple[dict, str]]:
    rows = []
    for line in raw.splitlines():
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError("non-object study row")
        rows.append((value, digest(line)))
    return rows


def load_screens(oracle: Path, gate: Path):
    data = json.loads(oracle.read_bytes())
    hashes = data.get("hashes")
    if (data.get("format") != "zeref-self-study-heldout-hashes-v1"
            or not isinstance(hashes, list) or not hashes
            or any(not isinstance(h, str) or not SHA.fullmatch(h) for h in hashes)
            or data.get("oracle_unique_normalized") != len(set(hashes))
            or len(hashes) != len(set(hashes))):
        raise ValueError("missing or invalid oracle hashes")
    gate_data = json.loads(gate.read_bytes())
    entries = gate_data.get("rows")
    short_sha = re.compile(r"[0-9a-f]{16}")
    if (not isinstance(entries, list) or not entries
            or gate_data.get("items") != len(entries)
            or any(not isinstance(r, dict) or not short_sha.fullmatch(str(r.get("p")))
                   or (r.get("a") is not None and not short_sha.fullmatch(str(r["a"])))
                   or not isinstance(r.get("pb"), list)
                   or any(not short_sha.fullmatch(str(h)) for h in r["pb"])
                   for r in entries)):
        raise ValueError("missing or invalid gate hashes")
    # Character prompts are also excluded by the existing mix builder. Some
    # are absent from the historical hashed screen; include their normalized
    # hashes without exposing their text in any receipt.
    scripts = Path(__file__).resolve().parent
    literal_prompts, _, _ = _screen_literal_sources(scripts.parent)
    character = next(ast.literal_eval(n.value)
        for n in ast.parse((scripts / "zeref_character_check.py").read_text()).body
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "CHARACTER_PROMPTS" for t in n.targets))
    if not character or not literal_prompts:
        raise ValueError("empty current gate screen")
    gate_prompt_hashes = {digest(normalize(p).encode()) for p in list(literal_prompts) + character}
    return set(hashes), gate_prompt_hashes, Screen(gate.parent, gate)


def validate_corrective_copy(example: dict, parent: dict) -> bool:
    # Deliberately separate from the TAUGHT definition's six-word minimum.
    # The recovery producer declares precisely this short word-copy example.
    if not isinstance(example, dict) or example.get("label") != "CORRECTIVE_COPY":
        return False
    if not validate_self_study_row(parent) or parent.get("narrator") != "teacher-recovery":
        return False
    topic = topic_from_prompt(prompt(parent)) or topic_from_answer(answer(parent))
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9' -]{0,63}", topic):
        return False
    if not 1 <= len(topic.split()) <= 6:
        return False
    return (example.get("user") == "Remember this word: " + topic + ". What word did I say?"
            and example.get("assistant") == topic + ".")


def join(mix: Path, source: Path, main: Path, oracle: Path, gate: Path, commit: str, blob: str):
    if not OID.fullmatch(commit) or not OID.fullmatch(blob):
        raise ValueError("invalid immutable source identifiers")
    source_raw = source.read_bytes()
    actual_blob = hashlib.sha1(b"blob " + str(len(source_raw)).encode() + b"\0" + source_raw).hexdigest()
    if actual_blob != blob:
        raise ValueError("source blob mismatch")
    held, current_gate, gate_screen = load_screens(oracle, gate)
    mix_raw = mix.read_bytes()
    existing = [row for row, _ in read_rows(mix_raw)]
    main_rows = [row for row, _ in read_rows(main.read_bytes())]
    source_rows = read_rows(source_raw)
    existing_by_prompt = {}
    for row in existing:
        existing_by_prompt.setdefault(normalize(prompt(row)), []).append(row)
    main_by_prompt = {normalize(prompt(row)): row for row in main_rows}
    receipts, additions = [], []
    counts = Counter()
    source_seen = set()

    def screen(q: str, a: str) -> str | None:
        if not normalize(q) or not a or "\u2014" in q + a or _SECRET.search(q + " " + a):
            return "forbidden_or_empty"
        if digest(normalize(q).encode()) in held:
            return "heldout_oracle"
        if digest(normalize(q).encode()) in current_gate:
            return "gate_exact"
        ok, reason = gate_screen.check(q, a)
        return None if ok else reason

    def emit(row, source_hash, kind, parent_hash=None):
        q, a = prompt(row), answer(row)
        failure = screen(q, a)
        if failure:
            counts[failure] += 1
            return False
        key = normalize(q)
        matches = existing_by_prompt.get(key, [])
        # Existing main corpus rows never enter twice. Existing mix rows
        # can prove the parent is already present, but not newly admitted.
        if matches:
            same = [r for r in matches if answer(r) == a and all(
                r.get(k) == row.get(k) for k in ("source", "label", "license", "origin"))]
            if not same:
                counts["duplicate_mix_prompt"] += 1
                return False
            counts["already_in_mix"] += 1
            receipts.append({"kind": kind, "status": "already_in_mix",
                             "source_row_sha256": source_hash,
                             "mix_row_sha256": digest(canonical(same[0])),
                             "mix_row_sha256s": sorted({digest(canonical(r)) for r in same}),
                             "parent_sha256": parent_hash, "pool_repeats": len(same),
                             "weight_at_recipe_20": row_fresh_weight(same[0], 20)})
            return True
        if key in main_by_prompt:
            counts["already_on_main_not_in_mix"] += 1
            return False
        if len(additions) >= MAX_NEW_ROWS:
            counts["bounded_round_cap"] += 1
            return False
        additions.append(row)
        existing_by_prompt[key] = [row]
        counts[kind] += 1
        receipts.append({"kind": kind, "status": "added", "source_row_sha256": source_hash,
                         "mix_row_sha256": digest(canonical(row)), "mix_row_sha256s": [digest(canonical(row))],
                         "parent_sha256": parent_hash,
                         "pool_repeats": 1, "weight_at_recipe_20": row_fresh_weight(row, 20)})
        return True

    # Latest first when the optional lane is capped. Source history stays intact.
    for parent, source_hash in reversed(source_rows):
        if not validate_self_study_row(parent):
            counts["invalid_taught"] += 1
            continue
        key = normalize(prompt(parent))
        if key in source_seen:
            counts["duplicate_source_prompt"] += 1
            continue
        source_seen.add(key)
        row = {"mode": "chat", "source": parent["source"], "label": "TAUGHT",
               "user": prompt(parent), "assistant": answer(parent),
               "origin": parent["origin"], "license": parent["license"],
               "study_source_commit": commit, "study_source_row_sha256": source_hash}
        for field in ("speaker_label", "narrator", "narration_provenance"):
            if field in parent:
                row[field] = parent[field]
        if not emit(row, source_hash, "TAUGHT"):
            continue
        recovery = (parent.get("narration_provenance") or {}).get("recovery") or {}
        examples = recovery.get("corrective_copy_examples", [])
        if not isinstance(examples, list):
            counts["invalid_copy"] += 1
            continue
        for ex in examples:
            if not isinstance(ex, dict) or ex.get("label") != "CORRECTIVE_COPY":
                continue  # definition remains its own TAUGHT parent, never a second copy
            if not validate_corrective_copy(ex, parent):
                counts["invalid_copy"] += 1
                continue
            copy = {"mode": "chat", "source": COPY_SOURCE, "label": "CORRECTIVE_COPY",
                    "user": ex["user"], "assistant": ex["assistant"],
                    "origin": parent["origin"], "license": parent["license"],
                    "speaker_label": "TEACHER_NOT_BEAST_VOICE",
                    "study_source_commit": commit, "study_source_row_sha256": digest(canonical(ex)),
                    "study_parent_sha256": source_hash}
            from zeref_served_shape import _copy_row
            # Encode the same user turn through Talk, including its system
            # scaffold. Never train a stripped answer if that context overflows.
            shape = _copy_row("study", [], copy["user"], copy["assistant"], [copy["assistant"]])
            for key in ("messages", "talk_inputs", "talk_copy", "copy_kind", "served_shape"):
                copy[key] = shape[key]
            emit(copy, copy["study_source_row_sha256"], "CORRECTIVE_COPY", source_hash)
    result = mix_raw + (b"\n" if mix_raw and not mix_raw.endswith(b"\n") and additions else b"")
    result += b"".join(canonical(r) + b"\n" for r in additions)
    receipt = {"schema": "zeref-006-self-study-join/v1", "status": "screened",
               "source_commit": commit, "source_blob": blob, "source_sha256": digest(source_raw),
               "source_rows": len(source_rows), "oracle_sha256": digest(oracle.read_bytes()),
               "gate_sha256": digest(gate.read_bytes()), "current_gate_hashes_sha256": digest(canonical(sorted(current_gate))),
               "current_gate_hashes_count": len(current_gate), "main_sha256": digest(main.read_bytes()),
               "mix_before_sha256": digest(mix_raw), "mix_after_sha256": digest(result),
               "mix_rows_before": len(existing), "mix_rows_after": len(existing) + len(additions),
               "counts": dict(counts), "rows": receipts,
               "measurement": "pool presence only; optimizer effect measured separately"}
    return result, receipt


def atomic_write(path: Path, content: bytes):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())
            f.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser()
    for name in ("mix", "source", "main", "oracle", "gate", "receipt"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--commit", required=True)
    p.add_argument("--blob", required=True)
    a = p.parse_args()
    try:
        result, receipt = join(a.mix, a.source, a.main, a.oracle, a.gate, a.commit, a.blob)
    except (ValueError, OSError, TypeError, KeyError) as e:
        receipt = {"schema": "zeref-006-self-study-join/v1", "status": "rejected",
                   "reason": type(e).__name__, "source_commit": a.commit, "rows": [],
                   "measurement": "none; mix unchanged"}
        a.receipt.write_text(json.dumps(receipt, sort_keys=True) + "\n")
        print("ZEREF_SELF_STUDY_JOIN=" + json.dumps(receipt, sort_keys=True), flush=True)
        return 1
    manifest = a.mix.with_suffix(".manifest.json")
    m = json.loads(manifest.read_text()) if manifest.is_file() else {}
    m.update({"rows": receipt["mix_rows_after"], "jsonl_sha256": receipt["mix_after_sha256"],
              "self_study_join": {k: v for k, v in receipt.items() if k != "rows"}})
    # Publish proof before replacing the mix, so a failed write cannot train
    # unreceipted new bytes. Trainer verifies the mix hash before tokenization.
    atomic_write(a.receipt, (json.dumps(receipt, sort_keys=True) + "\n").encode())
    atomic_write(manifest, (json.dumps(m, sort_keys=True, indent=1) + "\n").encode())
    atomic_write(a.mix, result)
    print("ZEREF_SELF_STUDY_JOIN=" + json.dumps({k: v for k, v in receipt.items() if k != "rows"}, sort_keys=True), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
