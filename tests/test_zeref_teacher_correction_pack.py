import sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
from zeref_chat_corpus import held,extra_slice
from zeref_teacher_correction_pack import validate,SOURCE
from zeref_educational_screen import screen_mix_rows
from zeref_training_recipe import is_fresh_source
def test_actual_teacher_correction_source(monkeypatch):
    monkeypatch.chdir(ROOT)
    rows=validate(ROOT,gate_prompts=held)
    mixed=extra_slice(f"evidence/{SOURCE}/dialogue.jsonl",.02,1,2788,held)
    assert len(rows)==len(mixed)==36
    assert all(r["admission_sha256"] and r["label"]=="TAUGHT" and r["license"]=="original" for r in mixed)
    assert is_fresh_source(SOURCE)
    assert all(a["assistant"]==b["assistant"] for a,b in zip(rows,mixed))
def test_probe_is_excluded():
    rows,receipt=screen_mix_rows([{"user":"What does a caterpillar become as it grows?","assistant":"A butterfly or moth.","source":SOURCE}],gate_prompts=held)
    assert not rows and receipt["excluded_rows"]==1
