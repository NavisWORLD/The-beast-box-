#!/usr/bin/env python3
"""Select the newest complete, quality-checked TAUGHT event from a verified self-study ledger.

The whole append-only ledger is verified before any lesson is emitted. A
malformed line, broken previous-hash link, or digest mismatch fails closed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from zeref_study_quality import is_ambiguous_topic, is_valid_narration, is_valid_zeref_narration
from zeref_license_registry import is_approved_study_source
from zeref_self_study_training import teacher_recovery_review_verified


def canonical(value: dict) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))


def verified_entries(stream):
    entries = []
    previous = "genesis"
    for line_number, line in enumerate(stream, start=1):
        if not line.strip():
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError("invalid JSON at ledger line %d" % line_number) from exc
        if not isinstance(entry, dict):
            raise ValueError("ledger entry is not an object at line %d" % line_number)
        if entry.get("prev") != previous:
            raise ValueError("previous-hash mismatch at ledger line %d" % line_number)
        payload = dict(entry)
        digest = payload.pop("hash", None)
        entry_id = payload.pop("id", None)
        if not isinstance(digest, str) or len(digest) != 64:
            raise ValueError("missing or malformed digest at ledger line %d" % line_number)
        try:
            int(digest, 16)
        except ValueError as exc:
            raise ValueError("non-hex digest at ledger line %d" % line_number) from exc
        expected = hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()
        if digest != expected or entry_id != digest[:16]:
            raise ValueError("digest verification failed at ledger line %d" % line_number)
        previous = digest
        entries.append(entry)
    return entries


def _valid_taught_entry(entry):
    row = entry.get("taught_row")
    if not isinstance(row, dict):
        return False
    question = entry.get("question")
    topic = entry.get("topic")
    answer = row.get("assistant")
    source_url = entry.get("source_url")
    if not isinstance(question, str) or not question.strip() or len(question) > 400:
        return False
    if not isinstance(topic, str) or not topic.strip() or len(topic) > 160:
        return False
    if not isinstance(answer, str) or not 3 <= len(answer.split()) <= 40:
        return False
    if is_ambiguous_topic(topic):
        return False
    narrator = row.get("narrator")
    if narrator == "teacher-recovery":
        provenance = entry.get("narration_provenance")
        if not isinstance(provenance, dict) or row.get("narration_provenance") != provenance:
            return False
        recovery = provenance.get("recovery")
        if not isinstance(recovery, dict):
            return False
        candidate_sha = hashlib.sha256(answer.encode("utf-8")).hexdigest()
        if (row.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"
                or provenance.get("narrator") != "teacher-recovery"
                or provenance.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"
                or not teacher_recovery_review_verified(provenance)
                or provenance.get("teacher_model") != "smollm2:360m"
                or not isinstance(provenance.get("source_excerpt"), str)
                or not provenance.get("source_excerpt")
                or not isinstance(provenance.get("narration_attempts"), list)
                or recovery.get("candidate_admitted") is not True
                or recovery.get("candidate") != answer
                or recovery.get("candidate_sha256") != candidate_sha
                or recovery.get("speaker_label") != "TEACHER_NOT_BEAST_VOICE"):
            return False
        if not (is_valid_narration(topic, answer)
                or is_valid_zeref_narration(
                    topic, answer, provenance["source_excerpt"])):
            return False
    elif narrator == "pinned-rawrphos":
        provenance = entry.get("narration_provenance")
        if not isinstance(provenance, dict) or row.get("narration_provenance") != provenance:
            return False
        if provenance.get("narrator") != "pinned-rawrphos":
            return False
        if provenance.get("teacher_review_passed") is not True:
            return False
        if not isinstance(provenance.get("teacher_model"), str) or not provenance["teacher_model"].strip():
            return False
        if provenance.get("release_asset_verified") is not True:
            return False
        for digest_name in ("checkpoint_sha256", "release_asset_sha256"):
            digest = provenance.get(digest_name)
            if not isinstance(digest, str) or len(digest) != 64:
                return False
            try:
                int(digest, 16)
            except ValueError:
                return False
        if not is_valid_zeref_narration(
            topic, answer, str(provenance.get("source_excerpt") or "")
        ):
            return False
    elif narrator is None:
        if not is_valid_narration(topic, answer):
            return False
    else:
        return False
    if row.get("label") != "TAUGHT" or row.get("mode") != "chat":
        return False
    if row.get("source") != "zeref-self-study-taught":
        return False
    if row.get("user") != question or row.get("assistant") != answer:
        return False
    license_name = entry.get("license")
    if row.get("license") != license_name:
        return False
    if row.get("origin") != source_url or not isinstance(source_url, str):
        return False
    if not is_approved_study_source(entry.get("source"), source_url, license_name):
        return False
    return entry.get("status") == "studied"


def _event_for_entry(entry):
    row = entry["taught_row"]
    event = {
        "event_id": entry["hash"],
        "question": entry["question"],
        "narration": row["assistant"],
        "source": entry["source_url"],
        "source_label": entry["source"],
        "license": entry["license"],
        "topic": entry["topic"],
        "confusion": entry.get("confusion_before"),
    }
    if entry.get("novelty") is not None:
        event["novelty"] = entry["novelty"]
    # Carry narrator provenance so Appetite applies the pinned narration
    # screen, not the legacy template screen that rejects her own words.
    if row.get("narrator") in ("pinned-rawrphos", "teacher-recovery"):
        provenance = entry.get("narration_provenance") or {}
        event["narrator"] = row["narrator"]
        if row.get("speaker_label"):
            event["speaker_label"] = row["speaker_label"]
        event["teacher_review_passed"] = provenance.get(
            "teacher_review_passed")
        event["source_excerpt"] = provenance.get("source_excerpt") or ""
        if row["narrator"] == "teacher-recovery":
            event["teacher_review"] = provenance.get("teacher_review")
            event["teacher_model_review_passed"] = (
                provenance.get("recovery") or {}).get("teacher_model_review_passed",
                                                        provenance.get("teacher_review_passed"))

    return event


def select_event(entries, consumed_ids=(), consumed_hashes=()):
    """Return the newest eligible TAUGHT event not already consumed by this layer."""
    consumed = {str(value) for value in consumed_ids if str(value)}
    consumed_fingerprints = {str(value) for value in consumed_hashes if str(value)}
    for entry in reversed(entries):
        if not _valid_taught_entry(entry) or entry.get("hash") in consumed:
            continue
        event = _event_for_entry(entry)
        # Appetite hashes the normalized result of validate_study_event().
        # That normalized shape omits source_label and strips the text fields.
        consumed_shape = {
            "event_id": str(event.get("event_id") or ""),
            "question": str(event.get("question") or "").strip(),
            "narration": str(event.get("narration") or "").strip(),
            "source": str(event.get("source") or "").strip(),
            "license": str(event.get("license") or "").strip(),
            "topic": str(event.get("topic") or ""),
            "confusion": event.get("confusion"),
        }
        # validate_study_event adds novelty to the normalized event when
        # present, and Appetite fingerprints that shape. It extracts the
        # bounded float from the novelty receipt dict, so mirror that
        # extraction exactly or the consumed-hash check misses every
        # novelty-carrying event and exactly-once rests on the id alone.
        novelty = event.get("novelty")
        if isinstance(novelty, dict):
            novelty = novelty.get("novelty")
        if isinstance(novelty, (int, float)) and not isinstance(novelty, bool):
            consumed_shape["novelty"] = min(1.0, max(0.0, float(novelty)))
        fingerprint = hashlib.sha256(canonical(consumed_shape).encode("utf-8")).hexdigest()
        if fingerprint in consumed_fingerprints:
            continue
        return event
    return None

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--state-file", type=Path,
                        help="optional layer state containing consumed_study_event_ids")
    args = parser.parse_args()
    try:
        consumed_ids = []
        if args.state_file and args.state_file.exists():
            state = json.loads(args.state_file.read_text(encoding="utf-8"))
            if not isinstance(state, dict):
                raise ValueError("layer state must be a JSON object")
            consumed_ids = state.get("consumed_study_event_ids", [])
            consumed_hashes = state.get("consumed_study_event_hashes", [])
            if not isinstance(consumed_ids, list) or any(not isinstance(value, str) for value in consumed_ids):
                raise ValueError("layer state consumed_study_event_ids must be a string list")
            if not isinstance(consumed_hashes, list) or any(not isinstance(value, str) for value in consumed_hashes):
                raise ValueError("layer state consumed_study_event_hashes must be a string list")
        else:
            consumed_hashes = []
        entries = verified_entries(sys.stdin)
        event = select_event(entries, consumed_ids, consumed_hashes)
    except ValueError as exc:
        sys.stderr.write("self-study ledger rejected: %s\n" % exc)
        return 2
    if event is not None:
        sys.stdout.write(json.dumps(event, sort_keys=True) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
