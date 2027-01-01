"""CST Memory Garden, Cory Shane Davis. Local private runtime notebook.

The durable runtime's checked continuity chain remains authoritative.
Garden records are ordinary explicit local memory, never a native optimizer
update, public corpus admission, or model/provider instruction.
"""
from __future__ import annotations
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re

SCHEMA = "cst-memory-garden/v1"
PRINCIPLES = (
    "Love first: protect warmth, Hebbian bonds, appetite, zero harm, zero rudeness and the heartbeat chain.",
    "Preserve, Learn, Measure, Reject: preserve identity and organs, learn from consented evidence, measure honestly, reject invalid data.",
    "Behavioral measurements trigger corrective education; they do not block growth, promotion, live upgrade or wake authorization. Technical integrity stays fail-closed.",
    "Teacher help is not Zeref speech; no consciousness claim, invented measurements or live quantum link.",
    "Private observations stay local; public contributions require separate explicit consent and review.",
)
SKILLS = ("reflect", "ruminate", "meditate")

def _md(text, limit=320):
    return re.sub(r"([\\`*_{}\[\]<>!#|])", r"\\\1", re.sub(r"[\x00-\x1f\x7f]", " ", str(text))[:limit])

def _lesson(row):
    if row.kind != "user_turn" or row.metadata.get("archived"):
        return None
    t = row.text.strip()
    if len(t) > 240 or re.search(r"\b(password|secret|token|address|phone|email|diagnosis|medical|credit card)\b", t, re.I):
        return None
    m = re.fullmatch(r"(?:actually[, ]+|no[, ]+)?(a|an) ([a-z][a-z' -]{0,40}) is ((?:a|an|something) [^.!?\n]{1,150})\.?", t, re.I)
    p = re.fullmatch(r"remember that I prefer ([^.!?\n]{1,150})\.?", t, re.I)
    if not m and not p:
        return None
    trigger = m.group(2).strip().lower() if m else "explicit local preference"
    value = m.group(3) if m else p.group(1)
    return {"source_id": row.id, "source_sha256": hashlib.sha256(row.text.encode()).hexdigest(),
            "trigger": trigger, "answer": value, "label": "TAUGHT_CANDIDATE",
            "scope": "local review only", "training_status": "candidate_not_trained"}

def snapshot(runtime):
    before = runtime.inspect()
    rows = list(reversed(runtime.memory.recent(limit=96)))
    after = runtime.inspect()
    if before["checkpoint_sha256"] != after["checkpoint_sha256"]:
        raise RuntimeError("runtime changed during notebook scan; retry")
    seen, old, lesson_rows = set(), [], []
    for row in rows:
        if row.kind in ("cst_garden_skill", "cst_garden_principles"):
            try:
                event = json.loads(row.text)
                if event.get("schema") == SCHEMA:
                    old.append(event)
                    seen.update(x["source_id"] for x in event.get("lessons", []))
            except (ValueError, KeyError, TypeError):
                continue
        item = _lesson(row)
        if item:
            lesson_rows.append(item)
    latest, revisions = {}, []
    for lesson in lesson_rows:
        prev = latest.get(lesson["trigger"])
        if prev and prev["answer"] != lesson["answer"]:
            revisions.append({"older": prev["source_id"], "newer": lesson["source_id"],
                              "trigger": lesson["trigger"], "status": "proposed_supersession_not_deleted",
                              "severity": "review", "tradeoffs": ["retain dated source", "review newer wording"]})
        latest[lesson["trigger"]] = lesson
    return before, rows, old, [x for x in lesson_rows if x["source_id"] not in seen], latest, revisions

def run_skill(runtime, skill, *, now=None):
    if skill not in (*SKILLS, "init"):
        raise ValueError("unknown garden skill")
    before, rows, old, unseen, latest, revisions = snapshot(runtime)
    if skill == "init" and runtime.memory.db.execute("SELECT 1 FROM memories WHERE kind=? LIMIT 1", ("cst_garden_principles",)).fetchone():
        return {"schema": SCHEMA, "status": "already_initialized", "chain_head": before["ledger_head"]}
    date = (now or datetime.now(timezone.utc)).isoformat()
    selected = unseen[-3:] if skill == "reflect" else unseen[:12] if skill == "ruminate" else []
    event = {"schema": SCHEMA, "label": "DERIVED", "skill": skill, "dated": date,
             "source_checkpoint": before["checkpoint_sha256"], "source_head": before["ledger_head"],
             "principles_version": 1, "revision": before["sequence"]+1,
             "principles": PRINCIPLES if skill == "init" else [],
             "lessons": selected, "principle_revisions": revisions[-12:] if skill == "meditate" else [],
             "current_principle_sources": [x["source_id"] for x in latest.values()],
             "decision": {"mode": "explicit_host", "probabilities": {k: int(k==skill) for k in (*SKILLS,"rest","init")},
                          "features": {"unreflected": len(unseen), "different_revisions": len(revisions)}},
             "model_invoked": False, "native_weights_changed": False, "public_training": False}
    # Reuse the existing memory + receipt + continuity transaction.
    saved = runtime.store_external_memory(json.dumps(event, sort_keys=True, ensure_ascii=False),
        kind="cst_garden_principles" if skill=="init" else "cst_garden_skill", metadata={"label":"DERIVED","source_checkpoint":before["checkpoint_sha256"],
        "training_status":"candidate_not_trained","scope":"local-only"}, expected_checkpoint=before["checkpoint_sha256"])
    return {"schema":SCHEMA,"skill":skill,"source_checkpoint":before["checkpoint_sha256"],
            "chain_head":runtime.inspect()["ledger_head"],"memory_id":saved["memory_id"],"lessons":len(selected),
            "revisions":len(event["principle_revisions"]),"native_weights_changed":False,"public_training":False}

def export_vault(runtime, directory, *, include_private=False):
    before, rows, old, unseen, latest, revisions = snapshot(runtime)
    out = Path(directory)
    if out.is_symlink():
        raise ValueError("notebook directory may not be a symlink")
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    # A nonempty folder outside this tool's fixed namespace must not be overwritten.
    names = ("Index.md","Diary.md","Lessons.md","Principles.md","Plans.md","Reading.md","Messages.md")
    if any((out/name).is_symlink() for name in names):
        raise ValueError("notebook files may not be symlinks")
    head = before["ledger_head"]
    # The generic runtime does not assert that a native Zeref pin is loaded.
    def f(title, lines):
        return f"---\ntitle: {title}\nchain_head: {head}\npin: ABSENT\ncycle: ABSENT\nprovenance: DERIVED\nscope: {'private-local' if include_private else 'local-redacted'}\n---\n\n# {title}\n\n"+"\n".join(lines)+"\n"
    files = {
        "Index.md": f("CST Memory Garden", ["[[Diary]] · [[Lessons]] · [[Principles]] · [[Plans]] · [[Reading]] · [[Messages]]","Bounded local read-only mirror. Chain is the source of truth."]),
        "Diary.md": f("Diary", [f"- Record {r.id}: {_md(r.kind,48)}" for r in rows] if include_private else [f"- {len(rows)} verified-window records; content withheld."]),
        "Lessons.md": f("Lessons", [f"- Candidate: {_md(x['trigger'])} → {_md(x['answer'])} (source {x['source_id']})" for x in latest.values()] if include_private else ["Private teaching excluded."]),
        "Principles.md": f("Principles", ["Version 1", *("- "+p for p in PRINCIPLES),
            *([f"- Local revision reference {x['older']} → {x['newer']}: proposed supersession, not deleted." for x in revisions] if include_private else [])]),
        "Plans.md": f("Plans", ["- Preserve current architecture and permissions.", "- Review contradictory lessons as dated proposals; tradeoffs: retain both or explicitly prefer latest."]),
        "Reading.md": f("Reading", [f"- {_md(e.get('skill'),32)} · {_md(e.get('dated'),40)}" for e in old] if include_private else ["Private choices excluded."]),
        "Messages.md": f("Messages", [f"- {_md(r.kind)}: {_md(r.text)}" for r in rows if r.kind in ("user_turn","assistant_turn")][-24:] if include_private else ["Private messages excluded."]),
    }
    for name, body in files.items():
        dest=out/name
        if dest.exists() and not ("\nprovenance: DERIVED\nscope: " in dest.read_text(encoding="utf-8") and "\nchain_head: " in dest.read_text(encoding="utf-8")):
            raise ValueError("refusing to overwrite an unrelated notebook file")
        tmp=out/(name+".tmp")
        fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        try:
            with os.fdopen(fd,"w",encoding="utf-8") as h: h.write(body)
            tmp.replace(dest)
        finally:
            if tmp.exists(): tmp.unlink()
    return {"schema":SCHEMA,"chain_head":head,"files":list(files),"private":include_private,"path":str(out)}

def plan_review(runtime, action):
    before, rows, old, unseen, latest, revisions = snapshot(runtime)
    return {"schema":SCHEMA,"skill":action,"label":"DERIVED","source_checkpoint":before["checkpoint_sha256"],
        "principles":PRINCIPLES,"local_correction_sources":[x["source_id"] for x in latest.values()],
        "steps":["verify chain","review local candidate source","measure outcome","retain dated receipt"] if action=="plan" else [],
        "issues":[{"severity":"review","older":x["older"],"newer":x["newer"],"tradeoffs":x["tradeoffs"]} for x in revisions],
        "executed":False,"model_invoked":False}

def write_starter_principles(root):
    """New profile, before its first durable runtime checkpoint exists."""
    out=Path(root)/"memory-garden"
    out.mkdir(mode=0o700,exist_ok=True)
    dest=out/"Principles.md"
    if dest.exists():
        return
    body="---\ntitle: Principles\nchain_head: ABSENT\npin: ABSENT\ncycle: ABSENT\nprovenance: DERIVED\nscope: local-redacted\n---\n\n# Principles\n\nVersion 1; starter before runtime genesis.\n"+"\n".join("- "+s for s in PRINCIPLES)+"\n"
    fd=os.open(dest,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,"w",encoding="utf-8") as h: h.write(body)
