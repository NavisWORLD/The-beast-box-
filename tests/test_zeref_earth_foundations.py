import json
from collections import Counter
from pathlib import Path

from scripts.zeref_chat_corpus import EXTRA, extra_slice, held, world_overlaps, _wwords
from scripts.zeref_educational_screen import verify_mix_rows
from scripts.zeref_lesson_dose import link
from scripts.zeref_ledger_guard import count_world_onboarding_lessons
from scripts.zeref_training_recipe import row_fresh_weight


def test_grounding_and_dose(monkeypatch):
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(root)
    path = "evidence/zeref-world-onboarding-002/dialogue.jsonl"
    rows = list(map(json.loads, Path(path).read_text().splitlines()))
    assert len(rows) == 110
    assert count_world_onboarding_lessons(root) == 206
    assert (path, 0.04, 1) in EXTRA
    assert Counter(r["form"] for r in rows) == dict.fromkeys(
        ["definition", "contrast", "grounded", "paraphrase", "review"], 22
    )
    assert verify_mix_rows(rows, gate_prompts=held)["excluded_rows"] == 0
    assert not any(world_overlaps(r["user"], [_wwords(p) for p in held]) for r in rows)
    mix = extra_slice(path, 0.04, 1, 2788, held)
    assert len(mix) == len(rows)
    for source, row in zip(rows, mix):
        assert row["assistant"] == source["assistant"]
        entry = {"source": row["source"]}
        link(row, entry)
        assert entry["lesson_id"] == row["admission_sha256"]
        assert row_fresh_weight(entry, 20) == 3
