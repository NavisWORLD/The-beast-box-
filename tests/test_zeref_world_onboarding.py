"""Earth onboarding provenance, screening, mix and retained exposure contracts."""
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from zeref_chat_corpus import EXTRA, extra_slice, held, world_overlaps, _wwords
from zeref_educational_screen import prompt_hash, verify_mix_rows
from zeref_lesson_dose import Exposure, link
from zeref_training_recipe import row_fresh_weight

PACK = ROOT / "evidence/zeref-world-onboarding-001"
PATH = "evidence/zeref-world-onboarding-001/dialogue.jsonl"
SOURCE = "zeref-world-onboarding-001"


def rows():
    return [json.loads(line) for line in (PACK / "dialogue.jsonl").read_text().splitlines()]


def test_original_pack_manifest_and_forms():
    raw = (PACK / "dialogue.jsonl").read_bytes()
    manifest = json.loads((PACK / "manifest.json").read_text())
    records = rows()
    assert len(records) == manifest["train_rows"] == 96
    assert hashlib.sha256(raw).hexdigest() == manifest["sha256"]
    assert len({prompt_hash(row["user"]) for row in records}) == 96
    assert Counter(row["subject"] for row in records) == manifest["by_subject"]
    assert len(manifest["by_subject"]) == 16
    by_concept = {}
    for row in records:
        assert row["split"] == "train" and row["label"] == "TAUGHT"
        assert row["source"] == SOURCE and row["license"] == "original"
        assert row["origin"] and row["author"]
        assert "\u2014" not in row["user"] + row["assistant"]
        by_concept.setdefault((row["subject"], row["topic"]), set()).add(row["form"])
    assert len(by_concept) == 48
    assert all(forms == {"direct", "transfer"} for forms in by_concept.values())
    assert verify_mix_rows(records, gate_prompts=held)["excluded_rows"] == 0
    assert not any(world_overlaps(row["user"], [_wwords(text) for text in held]) for row in records)


def test_active_bounded_admission_and_retained_dose(monkeypatch):
    monkeypatch.chdir(ROOT)
    assert (PATH, 0.04, 1) in EXTRA
    admitted = extra_slice(PATH, 0.04, 1, 2788, held)
    original = rows()
    assert len(admitted) == len(original)
    entries = []
    for before, after in zip(original, admitted):
        assert after["user"] == before["user"] and after["assistant"] == before["assistant"]
        assert after["cond_cluster"] == "subject:" + before["subject"]
        assert hashlib.sha256(json.dumps(before, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest() == after["admission_sha256"]
        entry = {"source": after["source"]}
        link(after, entry)
        assert entry["lesson_id"] == after["admission_sha256"]
        assert row_fresh_weight(entry, 20.0) == 3.0
        entries.append(entry)
    dose = Exposure(entries, [3.0] * len(entries))
    batch = dose.reserve([{} for _ in range(8)])
    assert sum("lesson_id" in row for row in batch) == 3
    dose.commit(1, batch)
    assert sum(r["kept_draws"] for r in dose.receipt(1)["rows"].values()) == 3
    assert sum(r["kept_draws"] for r in dose.receipt(0)["rows"].values()) == 0
