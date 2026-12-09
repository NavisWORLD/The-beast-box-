import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_onyxx_layer as O


STUDIED = {
    "schema": "zeref-self-study-ledger/v1",
    "id": "study-001",
    "status": "studied",
    "question": "What is the napping?",
    "search_query": "napping",
    "source": "DuckDuckGo instant answer (Wikipedia abstract)",
    "source_url": "https://en.wikipedia.org/wiki/Nap",
    "license": "CC-BY-SA-4.0",
    "taught_row": {
        "user": "What is the napping?",
        "assistant": "Napping is a short period of sleep.",
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
    },
    "topic": "napping",
    "confusion_before": 0.7,
}


def test_select_latest_valid_event_skips_failed_tail_and_never_invents(tmp_path):
    ledger = tmp_path / "self-study.jsonl"
    failed = {
        "schema": "zeref-self-study-ledger/v1",
        "id": "failed-002",
        "status": "search_failed:no_open_abstract",
        "question": "What is 307350000?",
        "license": "none",
        "taught_row": None,
        "search_query": "307350000",
    }
    ledger.write_text(json.dumps(STUDIED) + "\n" + json.dumps(failed) + "\n")
    assert O.select_latest_study_event(ledger) == STUDIED
    assert O.select_latest_study_event(ledger, last_id="study-001") is None


def test_select_latest_valid_event_skips_invalid_rows_and_returns_none_without_a_lesson(tmp_path):
    ledger = tmp_path / "self-study.jsonl"
    failed = {"id": "failed", "status": "narration_failed", "taught_row": None}
    ledger.write_text(json.dumps(failed) + "\n")
    assert O.select_latest_study_event(ledger) is None
    assert O.select_latest_study_event(tmp_path / "missing.jsonl") is None


def test_onyxx_consumes_each_study_event_once_then_returns_to_heartbeat(tmp_path):
    state = O.initial_state()
    first, state = O.run_onyxx_cycle(state, study_event=STUDIED)
    assert first["mode"] == "study"
    assert first["study_event_id"] == "study-001"
    assert state["onyxx"]["study_event_last_id"] == "study-001"
    second, state = O.run_onyxx_cycle(state, study_event=STUDIED)
    assert second["mode"] == "heartbeat"
    assert second["study_event_id"] is None
    assert state["onyxx"]["study_event_last_id"] == "study-001"



def test_selector_skips_legacy_empty_stage_when_validator_classifies_it_as_none(tmp_path, monkeypatch):
    empty = dict(STUDIED)
    empty["id"] = "study-empty"
    empty["taught_row"] = dict(STUDIED["taught_row"], assistant="")
    ledger = tmp_path / "self-study.jsonl"
    ledger.write_text(json.dumps(empty) + "\n" + json.dumps(STUDIED) + "\n")
    original = O._loop.validate_study_event

    def classify_empty(event):
        if not str((event.get("taught_row") or {}).get("assistant") or "").strip():
            return None
        return original(event)

    monkeypatch.setattr(O._loop, "validate_study_event", classify_empty)
    assert O.select_latest_study_event(ledger) == STUDIED
