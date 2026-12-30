"""Live-talk learning landing and validation.

Cory order 2026-12-27: Zeref learns while he talks. Browser Talk queues
owner corrections and autonomous study candidates in the append-only memory
ledger. This script is the honest landing bridge from an exported memory
bundle into the training pool. It never uploads anything, never invents a
teacher PASS, and never trains a candidate that was screened out.

Two evidence sources train through zeref_chat_corpus.EXTRA:
- evidence/zeref-live-dialogue/dialogue.jsonl: Emeth original corrective
  dialogue curriculum (greeting, feelings, why, identity only when asked).
- evidence/zeref-live-learning/dialogue.jsonl: landed owner corrections and
  screened autonomous study Q/A rows from exported Talk bundles.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

if __package__:
    from .zeref_memory_bundle_integrity import HEX, verify_owner_bundle
else:
    from zeref_memory_bundle_integrity import HEX, verify_owner_bundle

LIVE_DIALOGUE_PATH = "evidence/zeref-live-dialogue/dialogue.jsonl"
LIVE_LEARNING_PATH = "evidence/zeref-live-learning/dialogue.jsonl"
LIVE_SOURCES = ("zeref-live-dialogue", "zeref-owner-talk", "zeref-autonomous-study")
REQUIRED_TOPICS = {
    "greeting", "greeting_repair", "identity_asked", "cory_emeth",
    "feelings_safety", "why_how", "topic_hold",
    "clarification_humor_question", "senses_labels", "recall_earlier",
    "intent_contrast",
}
RUDE = re.compile(r"\b(stupid|idiot|hate you|shut up|kill|hurt you)\b", re.I)
IDENTITY = re.compile(r"\bi am zeref\b", re.I)


def _norm(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text or "").lower()))


def validate_live_row(row, *, curriculum=False):
    if not isinstance(row, dict):
        return False
    user = str(row.get("user") or "").strip()
    assistant = str(row.get("assistant") or "").strip()
    source = str(row.get("source") or "")
    if source not in LIVE_SOURCES:
        return False
    verified_owner = (source == "zeref-owner-talk" and row.get("label") == "TAUGHT"
                      and isinstance(row.get("approved_memory_head"), str)
                      and HEX.fullmatch(row["approved_memory_head"])
                      and isinstance(row.get("memory_hash"), str)
                      and HEX.fullmatch(row["memory_hash"])
                      and type(row.get("source_checkpoint_step")) is int
                      and row["source_checkpoint_step"] > 0)
    if not user or not assistant or (len(assistant.split()) < 2 and not verified_owner):
        return False
    if row.get("label") not in ("TAUGHT", "TAUGHT_CANDIDATE"):
        return False
    if not str(row.get("license") or "").strip():
        return False
    if not str(row.get("origin") or "").strip():
        return False
    if "\u2014" in user + assistant or RUDE.search(assistant):
        return False
    if curriculum:
        topic = str(row.get("topic") or "")
        if topic not in REQUIRED_TOPICS:
            return False
        if topic in ("greeting", "greeting_repair") and not re.search(
                r"\b(hello|hi|hey|heya|howdy|good morning|good evening|good afternoon)\b",
                assistant, re.I):
            return False
        if topic not in ("identity_asked", "intent_contrast", "cory_emeth") and IDENTITY.search(assistant):
            return False
        if topic == "why_how" and user.lower().startswith("why") and "because" not in assistant.lower():
            return False
    return True


def validate_curriculum(rows):
    counts = Counter(str(r.get("topic") or "") for r in rows)
    missing = sorted(REQUIRED_TOPICS - set(counts))
    invalid = [i for i, r in enumerate(rows) if not validate_live_row(r, curriculum=True)]
    return {
        "rows": len(rows),
        "topics": dict(sorted(counts.items())),
        "missing_topics": missing,
        "invalid_rows": invalid,
        "valid": not missing and not invalid and len(rows) >= 240,
    }


def _event_content(event):
    content = event.get("content")
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _study_qa(candidate):
    text = str(candidate or "").strip()
    match = re.search(r"(?:user|question)\s*:\s*(.+?)\s*(?:zeref|assistant|answer)\s*:\s*(.+)$",
                      text, re.I | re.S)
    if not match:
        return None
    user = " ".join(match.group(1).split())[:300]
    assistant = " ".join(match.group(2).split())[:500]
    if len(assistant.split()) < 2:
        return None
    return user, assistant


def rows_from_bundle_text(text, heldout_prompts=(), *, approved_head):
    """Only an independently approved exact device export can land lessons."""
    held = {_norm(p) for p in heldout_prompts if _norm(p)}
    rows = []
    skipped = Counter()
    for event in verify_owner_bundle(text, approved_head=approved_head):
        data = _event_content(event)
        row = None
        if event.get("type") == "correction_lesson":
            metadata = event["metadata"]
            if (data.get("schema") != "zeref-live-learning/v1" or data.get("label") != "TAUGHT" or data.get("source") != "zeref-owner-talk"
                    or data.get("trainingStatus") != "queued_training_pool"
                    or metadata.get("source") != "zeref-owner-talk"
                    or metadata.get("trainingStatus") != "queued_training_pool"
                    or type(metadata.get("checkpointStep")) is not int or metadata["checkpointStep"] <= 0):
                skipped["untrusted_correction"] += 1
                continue
            row = {
                "topic": "owner_correction",
                "user": str(data.get("user") or data.get("trigger") or "").strip(),
                "assistant": str(data.get("assistant") or "").strip(),
                "label": "TAUGHT",
                "source": "zeref-owner-talk",
                "license": "owner Talk correction, Cory device export",
                "origin": "Cory owner Talk correction exported from Zeref memory bundle",
                "author": "Cory",
                "training_status": "landed_training_pool",
                "memory_sequence": event.get("sequence"),
                "memory_hash": event.get("hash"),
                "approved_memory_head": approved_head,
                "source_checkpoint_step": metadata["checkpointStep"],
            }
        elif event.get("type") == "self_study_event":
            if (data.get("schema") != "zeref-live-learning/v1" or data.get("label") != "TAUGHT_CANDIDATE"
                    or data.get("source") != "zeref-autonomous-study"
                    or event["metadata"].get("source") != "zeref-autonomous-study"):
                skipped["untrusted_study"] += 1
                continue
            if data.get("accepted") is not True:
                skipped["study_screened_out"] += 1
                continue
            qa = _study_qa(data.get("candidate"))
            if qa is None:
                skipped["study_not_qa"] += 1
                continue
            row = {
                "topic": "autonomous_study",
                "user": qa[0],
                "assistant": qa[1],
                "label": "TAUGHT_CANDIDATE",
                "source": "zeref-autonomous-study",
                "license": "Zeref autonomous study candidate, screened on device",
                "origin": "Zeref pinned mouth autonomous study candidate exported from memory bundle",
                "author": "Zeref",
                "training_status": "landed_training_pool",
                "study_topic": data.get("topic"),
                "memory_sequence": event.get("sequence"),
                "memory_hash": event.get("hash"),
            }
        else:
            continue
        if _norm(row["user"]) in held:
            skipped["heldout"] += 1
            continue
        if not validate_live_row(row):
            skipped["invalid_row"] += 1
            continue
        rows.append(row)
    return rows, dict(skipped)


def row_key(row):
    payload = [row.get("source"), _norm(row.get("user")), _norm(row.get("assistant"))]
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False).encode()).hexdigest()


def append_rows(path, new_rows):
    target = Path(path)
    existing = []
    if target.is_file():
        for line in target.read_text().splitlines():
            if line.strip():
                existing.append(json.loads(line))
    seen = {row_key(r) for r in existing}
    added = []
    for row in new_rows:
        key = row_key(row)
        if key in seen:
            continue
        seen.add(key)
        added.append(row)
    if added:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a") as handle:
            for row in added:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    return {"existing": len(existing), "added": len(added), "total": len(existing) + len(added)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("validate-curriculum")
    check.add_argument("--path", default=LIVE_DIALOGUE_PATH)
    land = sub.add_parser("land-bundle")
    land.add_argument("--bundle", required=True)
    land.add_argument("--approved-head", required=True,
                      help="Exact head independently confirmed by the owner for this export; not copied from an untrusted bundle")
    land.add_argument("--out", default=LIVE_LEARNING_PATH)
    land.add_argument("--heldout", default="")
    args = parser.parse_args(argv)
    if args.command == "validate-curriculum":
        rows = [json.loads(line) for line in Path(args.path).read_text().splitlines() if line.strip()]
        receipt = validate_curriculum(rows)
        print(json.dumps(receipt, indent=2, sort_keys=True))
        return 0 if receipt["valid"] else 1
    heldout = []
    if args.heldout:
        for line in Path(args.heldout).read_text().splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
                heldout.append(parsed.get("user") or parsed.get("prompt") or "")
            except json.JSONDecodeError:
                heldout.append(line)
    rows, skipped = rows_from_bundle_text(
        Path(args.bundle).read_text(encoding="utf-8"), heldout,
        approved_head=args.approved_head)
    receipt = append_rows(args.out, rows)
    receipt["extracted"] = len(rows)
    receipt["skipped"] = skipped
    print(json.dumps(receipt, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
