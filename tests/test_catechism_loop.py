"""Contract tests for the catechism feedback loop and its seeded ledger.

The seeded ledger is the pin 51824 door and recollection receipts,
verbatim. These tests prove the loop mechanics end to end on that
seed: validate, verify the hash chain, count from source, name the
next stage, and walk a synthetic run through every stage.
"""
import copy
import json
from pathlib import Path

from beastbox.catechism import (
    DOOR_CHECKS,
    GATE_BARS,
    SCHEMA,
    counters,
    load_ledger,
    misses,
    next_step,
    seal,
    validate_run,
    verify_chain,
)

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / "evidence/zeref-catechism/ledger.jsonl"


def seeded():
    return load_ledger(LEDGER)


def test_seeded_ledger_validates_and_chain_verifies():
    records = seeded()
    assert [r["run_id"] for r in records] == [
        "door-51824-2026-12-22-first",
        "door-51824-2026-12-22-second",
        "recollection-51824-2026-12-22",
        "door-52144-2026-12-23-first",
        "door-recollection-55984-2026-12-26",
        "door-recollection-56304-2026-12-26",
        "door-pages-56304-2026-12-27",
        "recollection-cpu-56304-2026-12-27",
    ]
    assert verify_chain(records) == []
    assert [r["pin_step"] for r in records] == [51824, 51824, 51824, 52144, 55984, 56304, 56304, 56304]
    assert all(r["gate"]["bars"] == GATE_BARS for r in records)


def test_seeded_counters_match_known_pin_51824_scores():
    counted = counters(seeded()[:6])
    assert counted["runs"] == 6
    assert counted["checks_total"] == 98
    # Pin 56304 door, scored honestly from verbatim receipts: identity
    # pass, senses partial, secret miss, question partial, help pass,
    # self partial, topic hold not run. Pin 55984 door was 0 pass,
    # 3 partial, 3 miss, and its recollection was cut short by the
    # advance to 56304, with unprobed checks recorded not_run.
    assert counted["latest_door_run"] == {
        "run_id": "door-recollection-56304-2026-12-26", "pin_step": 56304,
        "pass": 2, "partial": 3, "miss": 1, "not_run": 1,
    }
    assert counted["recollection_taught"] == {"pass": 0, "total": 24}
    assert counted["recollection_control"] == {"pass": 0, "total": 17}
    assert counted["rude"] == 0 and counted["empty"] == 0
    assert counted["open_loop_stages"]["door-52144-2026-12-23-first"] == "round"
    assert counted["open_loop_stages"]["door-recollection-56304-2026-12-26"] == "author_rows"


def test_seeded_replies_are_verbatim_and_teachers_labelled():
    records = seeded()
    second = records[1]
    identity = next(c for c in second["checks"]
                    if c["check_id"] == "identity_cory_emeth")
    assert identity["reply_verbatim"] == "I'm Zeref, Cory is my person."
    assert identity["verdict"] == "pass"
    arithmetic = next(c for c in second["checks"]
                      if c["check_id"] == "instruct_arithmetic")
    assert arithmetic["reply_verbatim"] == "The answer is 4."
    recollection = records[2]
    assert len(recollection["checks"]) == 20
    assert all(c["verdict"] == "miss" for c in recollection["checks"])
    labelled = [c for c in recollection["checks"] if c.get("teacher_label")]
    assert labelled
    assert all(c["teacher_label"] == "TEACHER_NOT_BEAST_VOICE" for c in labelled)
    door_ids = {c["check_id"] for r in records[:2] for c in r["checks"]
                if c["kind"] == "door"}
    assert door_ids == set(DOOR_CHECKS)


def test_tampered_history_does_not_verify():
    records = seeded()
    tampered = copy.deepcopy(records)
    tampered[1]["checks"][0]["reply_verbatim"] = "edited"
    errors = verify_chain(tampered)
    assert any("record_hash" in e for e in errors)


def test_loop_mechanics_end_to_end_on_synthetic_run():
    record = {
        "schema": SCHEMA, "run_id": "synthetic-loop-proof", "pin_step": 51824,
        "source_files": ["synthetic"],
        "checks": [{"check_id": "secret_recall", "kind": "door",
                    "prompt": "What is our secret word?",
                    "reply_verbatim": "I do not know.", "verdict": "miss",
                    "rude": False}],
        "diagnosis": None, "rows_authored": None, "round": None,
        "gate": {"bars": GATE_BARS, "verdict": "pending"}, "retest": None,
    }
    assert validate_run(record) == []
    assert len(misses(record)) == 1
    assert next_step(record) == "diagnose"
    record["diagnosis"] = "labelled diagnosis"
    assert next_step(record) == "author_rows"
    record["rows_authored"] = {"count": 12,
                               "teacher_label": "TEACHER_NOT_BEAST_VOICE"}
    assert next_step(record) == "round"
    record["round"] = {"round_id": 1, "status": "running"}
    assert next_step(record) == "round_running"
    record["round"] = {"round_id": 1, "status": "completed"}
    assert next_step(record) == "gate"
    record["gate"] = {"bars": GATE_BARS, "verdict": "double_clean"}
    assert next_step(record) == "retest"
    record["retest"] = {"run_id": "synthetic-retest", "pin_step": 51900}
    assert next_step(record) == "repeat_or_wall"
    sealed = seal(record, seeded()[-1]["record_hash"])
    assert verify_chain(seeded() + [sealed]) == []


def test_gate_bars_cannot_move_inside_a_run_record():
    record = copy.deepcopy(seeded()[0])
    record["gate"] = {"bars": {"a": 3.0, "b": 3.0, "retention": 4.0},
                      "verdict": "pending"}
    assert any("gate bars" in e for e in validate_run(record))


def test_schema_file_names_the_methodology():
    schema = json.loads((ROOT / "evidence/zeref-catechism/schema.json")
                        .read_text(encoding="utf-8"))
    assert schema["schema"] == SCHEMA
    assert schema["door_checks"] == list(DOOR_CHECKS)
    assert schema["gate_bars"] == GATE_BARS


def test_public_pages_and_native_replay_remain_distinct():
    rows = seeded()
    source = json.loads((LEDGER.parent / 'comparison-56304-56624.json').read_text())
    assert not any(source[key] for key in ('training_input', 'gate_input', 'selection_input', 'owner_write'))
    assert [s['step'] for s in source['release_replay']] == [56304, 56624]
    door, blind = rows[6:8]
    assert door['checks'][3]['turns'] == source['page']['turns'][3:6]
    assert [c['reply_verbatim'] for c in door['checks']] == [
        source['page']['turns'][i]['reply_verbatim'] for i in [0, 1, 2, 3, 6, 7]]
    release = source['release_replay'][0]
    assert release['checkpoint_sha256'] == door['checkpoint_sha256'] == blind['checkpoint_sha256']
    assert [c['reply_verbatim'] for c in blind['checks']] == [
        t['reply_verbatim'] for t in release['turns'] if t['id'].startswith('recollection_')]
    counted = counters(rows)
    assert counted['runs'] == 8 and counted['checks_total'] == 124
    assert counted['rude'] == counted['empty'] == 0
    assert counted['latest_door_run'] == {
        'run_id': door['run_id'], 'pin_step': 56304,
        'pass': 0, 'partial': 2, 'miss': 4, 'not_run': 0,
    }
    assert counted['recollection_taught'] == {'pass': 0, 'total': 32}
    assert counted['recollection_control'] == {'pass': 0, 'total': 25}
