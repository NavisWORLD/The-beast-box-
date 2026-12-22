"""Contract tests for the 2026-12-21 door-topic tranche in lessons-006."""
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "evidence" / "zeref-lessons-006"


def _rows(name):
    return [json.loads(line) for line in
            (PACK / name).read_text(encoding="utf-8").splitlines()
            if line.strip()]


def test_manifest_counts_match_dialogue_source():
    rows = _rows("dialogue.jsonl")
    manifest = json.loads((PACK / "manifest.json").read_text())
    assert manifest["train_rows"] == len(rows) == 4401
    assert manifest["train_by_subject"] == {
        "animals": 15,
        "art": 12,
        "body": 13,
        "cooking": 12,
        "door_topics": 436,
        "english": 423,
        "family": 13,
        "feelings": 18,
        "geography": 20,
        "history": 18,
        "kindness": 18,
        "math": 43,
        "money": 13,
        "music": 12,
        "nature": 20,
        "plants": 13,
        "safety": 20,
        "school": 13,
        "science": 20,
        "space": 13,
        "time": 13,
        "weather": 12,
        "work": 12,
        "world_knowledge": 3199
}
    assert manifest["heldout_rows"] == 140
    assert manifest["heldout_loaded_for_training"] is False
    digest = hashlib.sha256(
        (PACK / "dialogue.jsonl").read_bytes()).hexdigest()
    assert manifest["sha256"]["dialogue.jsonl"] == digest


def test_door_tranche_shape_and_regex():
    rows = [r for r in _rows("dialogue.jsonl")
            if r.get("subject") == "door_topics"]
    assert len(rows) == 436
    topics = [r["topic"] for r in rows]
    assert len(topics) == len(set(topics))
    for prefix in ("senses-", "recall-", "arithmetic-",
                   "question-back-", "help-", "identity-"):
        assert sum(t.startswith(prefix) for t in topics) == 12
    for prefix, count in (("senses2-", 40), ("arith2-", 40),
                          ("identity2-", 24), ("recall2-", 32),
                          ("qback2-", 24), ("help2-", 24),
                          ("senses3-", 20), ("recall3-", 20),
                          ("qback3-", 16), ("identity3-", 16),
                          ("arith3-", 12), ("help3-", 12),
                          ("senses4-", 30), ("recall4-", 30),
                          ("senses5-", 12), ("recall5-", 12)):
        assert sum(t.startswith(prefix) for t in topics) == count
    for row in rows:
        assert row["source"] == "zeref-lessons-006"
        assert row["split"] == "train"
        assert row["teacher_role"] == "AUTHORED_BY_EMETH_FOR_CORY"
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]


def test_no_duplicate_prompts_and_heldout_disjoint():
    rows = _rows("dialogue.jsonl")
    prompts = [r["user"].strip().lower() for r in rows]
    assert len(prompts) == len(set(prompts))
    held = {r["user"].strip().lower() for r in _rows("heldout.jsonl")}
    assert held.isdisjoint(prompts)


def test_force_feed_long_tranche_shape():
    rows = [r for r in _rows("dialogue.jsonl")
            if r["topic"].startswith(("force-long-", "senses5-", "recall5-"))]
    assert len(rows) == 266
    for row in rows:
        sentences = re.findall(r"[^.!?]+[.!?]+", row["assistant"])
        assert 2 <= len(sentences) <= 4
        first_two = " ".join(s.strip() for s in sentences[:2])
        assert len(first_two) <= 160
        assert len(row["assistant"]) <= 340
        assert re.search(row["expect_regex"], row["assistant"])
        assert "\u2014" not in row["user"] + row["assistant"]
