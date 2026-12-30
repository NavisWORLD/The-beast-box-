import json
from pathlib import Path
from collections import Counter

from scripts.zeref_talk_repair import assess, classify, bounded_adjustment
from scripts.zeref_chat_corpus import EXTRA, extra_slice, held
from scripts.zeref_educational_screen import verify_mix_rows, prompt_hash
from scripts.zeref_ledger_guard import count_talk_repair_lessons
from scripts.zeref_lesson_dose import link
from scripts.zeref_training_recipe import row_fresh_weight

ROOT=Path(__file__).resolve().parents[1]
PATH="evidence/zeref-talk-repair-129/dialogue.jsonl"

def test_repeat_receipt_and_no_reply_rewrite():
    previous=[{"role":"assistant","content":"I am glad you are. Rawr."}]*2
    observed=assess("Stop repeating"," I am glad you are! Rawr.",previous)
    assert observed["exact_recent_repeat"] and observed["third_identical"]
    assert observed["intent"]=="repair" and observed["intent_form_hit"] is False
    assert observed["corrective_education_signal"]
    fresh=assess("Stop repeating","I'll try different words.",previous)
    assert fresh["intent_form_hit"] and not fresh["exact_recent_repeat"]
    assert bounded_adjustment(fresh)>bounded_adjustment(observed)
    assert classify("Why not say hello to me")=="why"
    assert classify("Ugh")=="frustration"
    assert classify("It's time to grow up zeref")=="growth"
    assert classify("Heya")=="greeting"

def test_corrective_pack_admission(monkeypatch):
    monkeypatch.chdir(ROOT)
    rows=list(map(json.loads,Path(PATH).read_text().splitlines()))
    assert count_talk_repair_lessons(ROOT)==48
    assert (PATH,.02,1) in EXTRA
    assert len({prompt_hash(r["user"]) for r in rows})==48
    assert Counter(r["form"] for r in rows)==dict.fromkeys(
        ["original","alternate","paraphrase","contrast"],12)
    assert verify_mix_rows(rows,gate_prompts=held)["excluded_rows"]==0
    assert not any(prompt_hash(q)==prompt_hash(r["user"]) for r in rows for q in
                   ["Ugh","It's time to grow up zeref","Stop repeating","Heya",
                    "Why not say hello to me","Are you scared of me","What are you"])
    mix=extra_slice(PATH,.02,1,2788,held)
    assert len(mix)==48
    assert [x["assistant"] for x in mix]==[x["assistant"] for x in rows]
    for row in mix:
        entry={"source":row["source"]}
        link(row,entry)
        assert entry["lesson_id"]==row["admission_sha256"]
        assert row_fresh_weight(entry,20)==3.0

def test_diagnostic_cond62_receipt_is_matched():
    p=ROOT/"evidence/zeref-talk-repair-129/cond62/cond62-proof.json"
    doc=json.loads(p.read_text())
    import hashlib, struct
    assert doc["pin"]==59504 and len(doc["rows"])==16
    assert all(doc["signal_present_mask"]) and len(doc["signal_present_mask"])==62
    assert "SIMULATED" in doc["signal_labels"]["spark_state"]
    assert "RECORDED-derived" in doc["signal_labels"]["respark"]
    for arm, vector in doc["arm_vectors"].items():
        assert len(vector)==62
        assert hashlib.sha256(struct.pack("<62f",*vector)).hexdigest()==doc["arm_hashes"][arm+"_sha256"]
    assert not any(doc["arm_vectors"]["zero"])
    assert doc["summary"]["authentic__zero"]["total_variation"]>0
    assert doc["answer_nll_per_token"]["authentic"]>doc["answer_nll_per_token"]["zero"]

def test_repair_probes_are_blocked_in_every_mix():
    from scripts.zeref_educational_screen import screen_mix_rows
    probes=[{"user":"Stop repeating","assistant":"A prior row", "source":"fixture"},
            {"user":"A new question about flowers and soil","assistant":"Another row","source":"fixture"}]
    kept, receipt=screen_mix_rows(probes,gate_prompts=["Unrelated reference"])
    assert probes[0] not in kept
    assert receipt["gate_collision_rows"] == 1
    assert probes[1] in kept

def test_next_round_probe_plan_is_never_admitted():
    from scripts.zeref_talk_repair_round import TOPIC,DISTRACTORS,COPY_Q
    from scripts.zeref_educational_screen import screen_mix_rows
    prompts=[x[0] for x in TOPIC]+[x["content"] for x in DISTRACTORS if x["role"]=="user"]+[COPY_Q]
    kept,report=screen_mix_rows([{"user":q,"assistant":"fixture","source":"fixture"} for q in prompts],
                                gate_prompts=["Independent fixture prompt"])
    assert kept==[] and report["gate_collision_rows"]==len(prompts)
    workflow=(ROOT/".github/workflows/zeref-continuous-learning-006.yml").read_text()
    assert workflow.index("Measure native Talk repair and intent transfer")>workflow.index("Measure paired study recollection after the round")
    assert "continue-on-error: true\n        timeout-minutes: 8" in workflow


def test_sense_corrective_examples_are_train_only():
    rows=list(map(json.loads,(ROOT/PATH).read_text().splitlines()))
    senses=[r for r in rows if r["topic"].startswith("senses-")]
    assert len(senses)==16 and all(r["label"]=="TAUGHT" and r["split"]=="train" for r in senses)
    from scripts.zeref_educational_screen import screen_mix_rows
    reported=[{"user":q,"assistant":"fixture","source":"fixture"} for q in ("Do you see anything","No do you see me in the camera")]
    kept,receipt=screen_mix_rows(reported,gate_prompts=["Independent fixture prompt"])
    assert kept==[] and receipt["gate_collision_rows"]==2
