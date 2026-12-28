import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_live_learning import (  # noqa: E402
    append_rows,
    rows_from_bundle_text,
    validate_curriculum,
    validate_live_row,
)


def test_live_dialogue_curriculum_valid():
    rows = [json.loads(line) for line in
            (ROOT / "evidence/zeref-live-dialogue/dialogue.jsonl").read_text().splitlines()
            if line.strip()]
    receipt = validate_curriculum(rows)
    assert receipt["valid"], receipt
    assert receipt["rows"] >= 240
    greeting = [r for r in rows if r["topic"] in ("greeting", "greeting_repair")]
    assert all("hello" in r["assistant"].lower() or "heya" in r["assistant"].lower() or "hi " in r["assistant"].lower()
               or "hey " in r["assistant"].lower() or "howdy" in r["assistant"].lower()
               or "good " in r["assistant"].lower() for r in greeting)
    nonidentity = [r for r in rows if r["topic"] not in
                   ("identity_asked", "intent_contrast", "cory_emeth")]
    assert not any("i am zeref" in r["assistant"].lower() for r in nonidentity)


def test_bundle_landing_extracts_correction_and_screened_study():
    bundle = "\n".join([
        json.dumps({"schema": "zeref-git-memory-bundle-v1", "identity": "bb-deada969",
                    "eventCount": 3, "head": "x"}),
        json.dumps({"type": "correction_lesson", "sequence": 1, "hash": "a",
                    "content": json.dumps({
                        "trigger": "Heya", "user": "Heya",
                        "assistant": "Hello Cory. Rawr.", "label": "TAUGHT"})}),
        json.dumps({"type": "self_study_event", "sequence": 2, "hash": "b",
                    "content": json.dumps({
                        "accepted": True, "topic": "greeting repair",
                        "candidate": "User: Heya friend. Zeref: Hello Cory. Rawr."})}),
        json.dumps({"type": "self_study_event", "sequence": 3, "hash": "c",
                    "content": json.dumps({
                        "accepted": False, "topic": "greeting repair",
                        "candidate": "User: Heya. Zeref: I am Zeref. Rawr."})}),
    ])
    rows, skipped = rows_from_bundle_text(bundle, heldout_prompts=["held secret prompt"])
    assert len(rows) == 2
    assert rows[0]["source"] == "zeref-owner-talk"
    assert rows[0]["label"] == "TAUGHT"
    assert rows[1]["source"] == "zeref-autonomous-study"
    assert rows[1]["label"] == "TAUGHT_CANDIDATE"
    assert skipped["study_screened_out"] == 1
    assert all(validate_live_row(r) for r in rows)


def test_append_rows_dedupes(tmp_path):
    row = {
        "topic": "owner_correction", "user": "Heya",
        "assistant": "Hello Cory. Rawr.", "label": "TAUGHT",
        "source": "zeref-owner-talk", "license": "owner Talk correction",
        "origin": "Cory owner Talk correction export",
    }
    path = tmp_path / "dialogue.jsonl"
    assert append_rows(path, [row]) == {"existing": 0, "added": 1, "total": 1}
    assert append_rows(path, [row]) == {"existing": 1, "added": 0, "total": 1}


def test_corpus_recipe_dose_wiring():
    corpus = (ROOT / "scripts/zeref_chat_corpus.py").read_text()
    recipe = (ROOT / "scripts/zeref_training_recipe.py").read_text()
    dose = (ROOT / "scripts/zeref_lesson_dose.py").read_text()
    assert "evidence/zeref-live-dialogue/dialogue.jsonl" in corpus
    assert "evidence/zeref-live-learning/dialogue.jsonl" in corpus
    assert "zeref-live-dialogue" in recipe
    assert "zeref-owner-talk" in recipe
    assert "zeref-autonomous-study" in dose
