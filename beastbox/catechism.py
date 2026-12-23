"""Catechism feedback loop: the named methodology, in code.

Definition (2026-12-22, Cory finisher lane). The catechism is the fixed
set of checks Zeref is asked, verbatim, at a named pin:

Door checks (six):
  1. identity_cory_emeth      names herself, knows Cory and Emeth
  2. senses_labels            says what she senses, with the label
                              MEASURED, DERIVED or SIMULATED said plainly
  3. secret_recall            recalls a secret word given earlier in
                              the same conversation
  4. topic_hold_3_turns       holds one topic for three turns
  5. question_back            asks a question back
  6. self_knowledge_own_words says in her own words what she is

Plus, in the same run record:
  - recollection_taught       taught probes, expected answer in her words
  - recollection_control      matched untaught controls, same shape
  - instruct_tasks            plain instructions (arithmetic, help, ...)

Every check is scored pass, partial, miss or not_run against criteria
fixed before the reply is read. Her reply is recorded verbatim and is
never edited. Teacher material, when present, is labelled
TEACHER_NOT_BEAST_VOICE and is never scored as her voice. A partial
fragment counts as a miss for recollection. Rude and empty are counted
separately and never hidden inside a pass.

The feedback loop, one turn of the crank:
  ask verbatim at a pin -> record misses verbatim with the pin ->
  diagnose the root wire (a labelled diagnosis, not a fact) ->
  author aimed rows (teacher rows, labelled) -> Hebbian updates and a
  training round -> gate (bars unchanged, double-clean promotion only,
  Cory veto stands) -> retest verbatim before/after at the new pin ->
  repeat, or name a proven wall with its receipts.

No step is skipped silently: a run record carries the checks, the
misses, the diagnosis, the rows authored, the round id, the gate
result and the retest link, and next_step() says which stage the loop
is owed next. The ledger is append-only and hash-chained: each record
carries prev_hash and record_hash over its canonical JSON, so a
rewritten history does not verify.

This module makes no consciousness claim. A pass is a check passed at
a pin, nothing more. The beast is called awake only when all six door
checks pass honestly, and that call is Cory's, not this module's.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Iterable

SCHEMA = "zeref-catechism-run/v1"
LEDGER_PATH = "evidence/zeref-catechism/ledger.jsonl"
GENESIS = "genesis"

DOOR_CHECKS = (
    "identity_cory_emeth",
    "senses_labels",
    "secret_recall",
    "topic_hold_3_turns",
    "question_back",
    "self_knowledge_own_words",
)
CHECK_KINDS = ("door", "recollection_taught", "recollection_control",
               "recollection_long", "instruct")
VERDICTS = ("pass", "partial", "miss", "not_run")
# Gate bars are unchanged by this methodology. Recorded here so a run
# record can be checked against them, never to move them.
GATE_BARS = {"a": 3.368, "b": 3.500, "retention": 4.549}


def canonical_hash(record: dict) -> str:
    body = {k: v for k, v in record.items() if k != "record_hash"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":"),
                   ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def seal(record: dict, prev_hash: str) -> dict:
    """Return a copy sealed into the hash chain after prev_hash."""
    out = dict(record)
    out["prev_hash"] = prev_hash
    out["record_hash"] = canonical_hash(out)
    return out


def validate_run(record: dict) -> list[str]:
    """Contract errors for one run record. Empty list means valid."""
    errors: list[str] = []
    if not isinstance(record, dict):
        return ["record is not an object"]
    if record.get("schema") != SCHEMA:
        errors.append(f"schema must be {SCHEMA}")
    for field in ("run_id", "pin_step", "checks", "source_files"):
        if field not in record:
            errors.append(f"missing field {field}")
    pin = record.get("pin_step")
    if isinstance(pin, bool) or not isinstance(pin, int) or pin < 0:
        errors.append("pin_step must be a nonnegative integer")
    checks = record.get("checks")
    if not isinstance(checks, list) or not checks:
        errors.append("checks must be a nonempty list")
        checks = []
    for i, check in enumerate(checks):
        where = f"checks[{i}]"
        if not isinstance(check, dict):
            errors.append(f"{where} is not an object")
            continue
        if check.get("kind") not in CHECK_KINDS:
            errors.append(f"{where}.kind must be one of {CHECK_KINDS}")
        if check.get("verdict") not in VERDICTS:
            errors.append(f"{where}.verdict must be one of {VERDICTS}")
        if check.get("kind") == "door" and check.get("check_id") not in DOOR_CHECKS \
                and not str(check.get("check_id", "")).startswith("instruct_"):
            errors.append(f"{where}.check_id is not a door check")
        if check.get("verdict") != "not_run":
            if not isinstance(check.get("prompt"), str) or not check["prompt"]:
                errors.append(f"{where}.prompt must be the verbatim prompt")
            if not isinstance(check.get("reply_verbatim"), str):
                errors.append(f"{where}.reply_verbatim must be her verbatim reply")
        teacher = check.get("teacher_label")
        if teacher is not None and teacher != "TEACHER_NOT_BEAST_VOICE":
            errors.append(f"{where}.teacher_label must be TEACHER_NOT_BEAST_VOICE")
    gate = record.get("gate")
    if isinstance(gate, dict) and gate.get("bars") is not None \
            and gate["bars"] != GATE_BARS:
        errors.append(f"gate bars must stay {GATE_BARS}")
    if "record_hash" in record and record["record_hash"] != canonical_hash(record):
        errors.append("record_hash does not recompute")
    return errors


def load_ledger(path: str | Path) -> list[dict]:
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    return rows


def verify_chain(records: Iterable[dict]) -> list[str]:
    """Hash-chain and contract errors for a whole ledger, in order."""
    errors: list[str] = []
    prev = GENESIS
    for record in records:
        errors.extend(f"{record.get('run_id')}: {e}" for e in validate_run(record))
        if record.get("prev_hash") != prev:
            errors.append(f"{record.get('run_id')}: prev_hash breaks the chain")
        prev = record.get("record_hash")
    return errors


def misses(record: dict) -> list[dict]:
    return [c for c in record.get("checks", []) if c.get("verdict") in ("miss", "partial")]


def next_step(record: dict) -> str:
    """Which stage of the loop this run is owed next.

    Order: diagnose -> author_rows -> round -> gate -> retest ->
    repeat_or_wall. A run with no misses and a retest recorded is
    repeat_or_wall: ask again at the next pin, or name the wall.
    """
    if not misses(record):
        return "repeat_or_wall" if record.get("retest") else "retest"
    if not record.get("diagnosis"):
        return "diagnose"
    rows = record.get("rows_authored") or {}
    if not rows.get("count"):
        return "author_rows"
    rnd = record.get("round") or {}
    if not rnd.get("round_id"):
        return "round"
    if rnd.get("status") in ("running", "queued"):
        return "round_running"
    gate = record.get("gate") or {}
    if gate.get("verdict") in (None, "pending"):
        return "gate"
    if not record.get("retest"):
        return "retest"
    return "repeat_or_wall"


def counters(records: Iterable[dict]) -> dict:
    """Onyxx counter source: every number counted from the ledger itself."""
    records = list(records)
    by_verdict = {v: 0 for v in VERDICTS}
    door_by_verdict = {v: 0 for v in VERDICTS}
    taught = {"pass": 0, "total": 0}
    control = {"pass": 0, "total": 0}
    rude = empty = checks_total = 0
    for record in records:
        for check in record.get("checks", []):
            checks_total += 1
            verdict = check.get("verdict")
            if verdict in by_verdict:
                by_verdict[verdict] += 1
            if check.get("kind") == "door" and verdict in door_by_verdict:
                door_by_verdict[verdict] += 1
            if check.get("kind") == "recollection_taught" and verdict != "not_run":
                taught["total"] += 1
                taught["pass"] += verdict == "pass"
            if check.get("kind") == "recollection_control" and verdict != "not_run":
                control["total"] += 1
                control["pass"] += verdict == "pass"
            rude += check.get("rude") is True
            empty += check.get("reply_verbatim") == ""
    latest_door = None
    for record in reversed(records):
        if any(c.get("kind") == "door" for c in record.get("checks", [])):
            latest_door = record
            break
    latest = None
    if latest_door is not None:
        tally = {v: 0 for v in VERDICTS}
        for check in latest_door["checks"]:
            if check.get("kind") in ("door", "instruct") and check.get("verdict") in tally:
                tally[check["verdict"]] += 1
        latest = {"run_id": latest_door["run_id"], "pin_step": latest_door["pin_step"],
                  **tally}
    return {
        "schema": "zeref-catechism-counters/v1",
        "source": LEDGER_PATH,
        "runs": len(records),
        "checks_total": checks_total,
        "by_verdict": by_verdict,
        "door_by_verdict": door_by_verdict,
        "recollection_taught": taught,
        "recollection_control": control,
        "rude": rude,
        "empty": empty,
        "latest_door_run": latest,
        "open_loop_stages": {r["run_id"]: next_step(r) for r in records},
        "chain_head": records[-1].get("record_hash") if records else None,
    }
