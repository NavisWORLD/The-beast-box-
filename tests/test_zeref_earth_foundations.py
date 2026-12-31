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
    assert count_world_onboarding_lessons(root) == 254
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


def test_geometry_and_earth_new_pack(monkeypatch):
    from scripts.zeref_educational_screen import prompt_hash, screen_mix_rows
    root = Path(__file__).resolve().parents[1]
    monkeypatch.chdir(root)
    path = "evidence/zeref-world-onboarding-003/dialogue.jsonl"
    rows = list(map(json.loads, Path(path).read_text().splitlines()))
    assert len(rows) == 48
    assert Counter(r["form"] for r in rows) == dict.fromkeys(["definition","grounded","contrast"],16)
    assert all(r["measurement_claim"] is False and r["label"] == "TAUGHT" for r in rows)
    assert (path, 0.04, 1) in EXTRA
    assert verify_mix_rows(rows, gate_prompts=held)["excluded_rows"] == 0
    pack = Path(path).parent
    probes = list(map(json.loads, (pack/"heldout.jsonl").read_text().splitlines()))
    hashes = json.loads((pack/"heldout-hashes.json").read_text())["hashes"]
    assert sorted(prompt_hash(p["user"]) for p in probes) == hashes
    assert screen_mix_rows(probes, gate_prompts=held)[1]["excluded_rows"] == len(probes)
    mix = extra_slice(path,0.04,1,2788,held)
    assert len(mix)==len(rows)
    for source,row in zip(rows,mix):
        assert row["assistant"]==source["assistant"]
        assert not row.get("recorded_cond62")
        entry={"source":row["source"]}
        link(row,entry)
        assert entry["lesson_id"]==row["admission_sha256"]
        assert row_fresh_weight(entry,20)==3


def test_geometry_mask_preserves_other_rows():
    import torch
    from scripts.zeref_sensory_education import mask_concept_conditions
    source="zeref-world-onboarding-003"
    x=torch.ones(3,62)
    out,drop,n=mask_concept_conditions([{"source":"ordinary"},{"source":source},{"source":"other"}],x,[False]*3,source=source)
    assert n==1 and drop==[False,True,False]
    assert torch.equal(out[0],x[0]) and torch.equal(out[2],x[2])
    assert not torch.count_nonzero(out[1])
