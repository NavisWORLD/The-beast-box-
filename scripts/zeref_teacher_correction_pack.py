"""Validate a new original, public, teacher-guided practice tranche."""
import hashlib,json
from pathlib import Path
from zeref_educational_screen import screen_mix_rows,prompt_hash
SOURCE="zeref-teacher-correction-c136"
def validate(root,gate_prompts=None):
    p=Path(root)/"evidence"/SOURCE
    raw=(p/"dialogue.jsonl").read_bytes()
    m=json.loads((p/"manifest.json").read_text())
    rows=[json.loads(line) for line in raw.splitlines()]
    if (m.get("schema")!="zeref-teacher-correction-c136/v1"
            or m.get("teacher_context_label")!="TEACHER_NOT_BEAST_VOICE"
            or m.get("sha256")!=hashlib.sha256(raw).hexdigest()
            or m.get("train_rows")!=len(rows) or len(rows)!=36):
        raise ValueError("teacher correction source identity mismatch")
    if any(r.get("source")!=SOURCE or r.get("mode")!="chat" or r.get("split")!="train"
           or r.get("label")!="TAUGHT" or r.get("license")!="original"
           or r.get("measurement_claim") is not False
           or not isinstance(r.get("assistant"),str) or len(r["assistant"].split())<3
           or "TEACHER_NOT_BEAST_VOICE" not in r.get("origin","")
           for r in rows):
        raise ValueError("invalid teacher correction row")
    if len({prompt_hash(r["user"]) for r in rows})!=len(rows):
        raise ValueError("duplicate teacher correction prompts")
    kept,receipt=screen_mix_rows(rows,gate_prompts=gate_prompts)
    if kept!=rows or receipt["excluded_rows"]:
        raise ValueError("teacher correction overlaps heldout")
    return rows
