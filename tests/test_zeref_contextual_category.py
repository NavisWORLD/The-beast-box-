import copy
import json
from pathlib import Path
import pytest

from scripts.zeref_contextual_category_pack import SOURCE, PACK, validate, probes, training_rows
from scripts.zeref_educational_screen import screen_mix_rows, verify_mix_rows, prompt_hash
from scripts.zeref_training_recipe import row_fresh_weight

ROOT=Path(__file__).resolve().parents[1]
PATH=str(PACK/"dialogue.jsonl")


def test_actual_category_curriculum_admission(monkeypatch):
    from scripts.zeref_chat_corpus import EXTRA,extra_slice,held
    from scripts.zeref_served_shape import apply_served_shape
    from scripts.zeref_lesson_dose import link
    monkeypatch.chdir(ROOT)
    original=validate(ROOT)
    assert len(original)==48 and (PATH,.02,1) in EXTRA
    actual=extra_slice(PATH,.02,1,2788,held)
    assert len(actual)==48
    assert [(r["user"],r["assistant"]) for r in actual]==[(r["user"],r["assistant"]) for r in original]
    assert verify_mix_rows(actual,gate_prompts=held)["excluded_rows"]==0
    for row in actual:
        assert row["label"]=="TAUGHT" and row["measurement_claim"] is False and row["admission_sha256"]
        entry={"source":row["source"]}
        link(row,entry)
        assert entry["lesson_id"]==row["admission_sha256"]
        assert row_fresh_weight(entry,20)==3
    clone=copy.deepcopy(actual)
    assert apply_served_shape(clone,set(),{},lambda *_a,**_k:[],fraction=1)["rows"]==0


def test_every_heldout_question_denied_and_entities_disjoint():
    rows=probes()
    assert len(rows)==96 and len({prompt_hash(r["user"]) for r in rows})==96
    assert not {r["subject"] for r in rows}&{r["topic"] for r in training_rows()}
    fixture=[{"user":r["user"],"assistant":"fixture","source":"fixture"} for r in rows]
    fixture.append({"user":"A separate context.","assistant":"fixture","source":"fixture","messages":[{"role":"user","content":rows[0]["user"]}]})
    kept,receipt=screen_mix_rows(fixture,gate_prompts=["Unrelated fixture"])
    assert kept==[] and receipt["gate_collision_rows"]==97


def test_absent_signal_and_manifest_fail_closed(tmp_path):
    import torch
    from scripts.zeref_sensory_education import mask_concept_conditions
    from scripts.zeref_contextual_category_pack import build
    build(tmp_path)
    p=tmp_path/PACK/"dialogue.jsonl"
    p.write_text(p.read_text().replace("nurses its young","imaginary fake fact"))
    with pytest.raises(ValueError):validate(tmp_path)
    cond=torch.ones(2,62)
    result,dropped,n=mask_concept_conditions([{"source":"other"},{"source":SOURCE}],cond,[False,False],source=SOURCE)
    assert n==1 and dropped==[False,True] and torch.equal(result[0],cond[0]) and not result[1].any()
    with pytest.raises(ValueError):mask_concept_conditions([{"source":SOURCE,"recorded_cond62":[0]*62}],torch.ones(1,62),[False],source=SOURCE)


def test_previous_native_instruction_also_has_optimizer_lesson_id():
    from scripts.zeref_lesson_dose import link
    from scripts.zeref_native_instruct_pack import validate as validate_native
    row=validate_native(ROOT)[0]
    entry={"source":row["source"]}
    link(row,entry)
    assert entry["lesson_id"] and entry["lesson_license"]=="original"
