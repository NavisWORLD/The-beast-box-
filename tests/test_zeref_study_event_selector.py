"""Only complete, narrated lessons from a verified self-study chain are consumed."""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTOR = ROOT / "scripts" / "zeref_select_study_event.py"


def _chain(rows):
    result = []
    previous = "genesis"
    for row in rows:
        entry = {**row, "prev": previous}
        digest = hashlib.sha256(
            json.dumps(entry, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        entry["hash"] = digest
        entry["id"] = digest[:16]
        result.append(entry)
        previous = digest
    return result


def _run(entries, raw_override=None, state_path=None):
    raw = raw_override if raw_override is not None else "\n".join(
        json.dumps(x, ensure_ascii=False) for x in entries
    ) + ("\n" if entries else "")
    command = [sys.executable, str(SELECTOR)]
    if state_path is not None:
        command.extend(["--state-file", str(state_path)])
    return subprocess.run(
        command, input=raw, text=True,
        capture_output=True, check=False,
    )


def test_selector_skips_failed_tail_and_returns_latest_completed_event():
    taught = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://en.wikipedia.org/wiki/Fortification",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
        "confusion_before": 0.3,
        "taught_row": {
            "assistant": "The fort is a strong place built for protection.",
            "label": "TAUGHT",
            "license": "CC-BY-SA-4.0",
            "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/Fortification",
            "source": "zeref-self-study-taught",
            "user": "What is a fort?",
        },
    }
    failed = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "narration_failed",
        "question": "What is a moon?",
        "source_url": "https://en.wikipedia.org/wiki/Moon",
        "license": "CC-BY-SA-4.0",
        "topic": "moon",
        "taught_row": None,
    }
    entries = _chain([taught, failed])
    proc = _run(entries)
    assert proc.returncode == 0, proc.stderr
    event = json.loads(proc.stdout)
    assert event == {
        "event_id": entries[0]["hash"],
        "question": "What is a fort?",
        "narration": "The fort is a strong place built for protection.",
        "source": "https://en.wikipedia.org/wiki/Fortification",
        "source_label": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
        "confusion": 0.3,
    }



def test_selector_rejects_malformed_narration_even_with_valid_source():
    bad = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": "What is the napping?",
        "source_url": "https://en.wikipedia.org/wiki/Nap",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "topic": "napping",
        "confusion_before": 0.8,
        "taught_row": {
            "assistant": "The napping is there are multiple different types.",
            "label": "TAUGHT",
            "license": "CC-BY-SA-4.0",
            "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/Nap",
            "source": "zeref-self-study-taught",
            "user": "What is the napping?",
        },
    }
    proc = _run(_chain([bad]))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""


def test_selector_rejects_bare_dimension_even_when_row_is_taught():
    bad = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": "What is the 42d?",
        "source_url": "https://en.wikipedia.org/wiki/42nd",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "topic": "42d",
        "confusion_before": 0.8,
        "taught_row": {
            "assistant": "The 42d is 42nd is the ordinal form.",
            "label": "TAUGHT",
            "license": "CC-BY-SA-4.0",
            "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/42nd",
            "source": "zeref-self-study-taught",
            "user": "What is the 42d?",
        },
    }
    proc = _run(_chain([bad]))
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""



def test_selector_returns_empty_for_verified_ledger_without_taught_rows():
    entries = _chain([{
        "schema": "zeref-self-study-ledger/v1",
        "status": "search_failed",
        "question": "x",
        "taught_row": None,
    }])
    proc = _run(entries)
    assert proc.returncode == 0
    assert proc.stdout == ""


def test_selector_rejects_tampered_payload_and_emits_no_event():
    entries = _chain([{
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://example.org/fort",
        "license": "CC-BY-SA-4.0",
        "taught_row": {"assistant": "A fort protects a place."},
    }])
    entries[0]["taught_row"]["assistant"] = "Tampered lesson."
    proc = _run(entries)
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "digest verification failed" in proc.stderr


def test_selector_rejects_broken_link_and_malformed_json():
    entries = _chain([
        {"schema": "zeref-self-study-ledger/v1", "status": "search_failed"},
        {"schema": "zeref-self-study-ledger/v1", "status": "studied",
         "question": "Q", "source_url": "https://example.org",
         "license": "CC-BY-SA-4.0", "taught_row": {"assistant": "A"}},
    ])
    entries[1]["prev"] = "wrong"
    proc = _run(entries)
    assert proc.returncode == 2 and proc.stdout == ""
    proc = _run([], raw_override='{"broken":\n')
    assert proc.returncode == 2 and proc.stdout == ""


def test_selector_skips_already_consumed_newest_event_and_returns_previous_unconsumed(tmp_path):
    first = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://en.wikipedia.org/wiki/Fortification",
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
        "confusion_before": 0.3,
        "taught_row": {
            "assistant": "The fort is a strong place built for protection.",
            "label": "TAUGHT", "license": "CC-BY-SA-4.0", "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/Fortification",
            "source": "zeref-self-study-taught", "user": "What is a fort?",
        },
    }
    second = {
        **first,
        "question": "What is a moon?",
        "source_url": "https://en.wikipedia.org/wiki/Moon",
        "topic": "moon",
        "taught_row": {
            **first["taught_row"],
            "assistant": "The moon is Earth's natural satellite.",
            "origin": "https://en.wikipedia.org/wiki/Moon",
            "user": "What is a moon?",
        },
    }
    entries = _chain([first, second])
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"consumed_study_event_ids": [entries[1]["hash"]]}))
    proc = _run(entries, state_path=state)
    assert proc.returncode == 0, proc.stderr
    event = json.loads(proc.stdout)
    assert event["event_id"] == entries[0]["hash"]
    assert event["topic"] == "fort"


def test_selector_returns_empty_when_all_eligible_events_were_consumed(tmp_path):
    taught = {
        "schema": "zeref-self-study-ledger/v1", "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://en.wikipedia.org/wiki/Fortification",
        "source": "Wikipedia", "license": "CC-BY-SA-4.0", "topic": "fort",
        "confusion_before": 0.3,
        "taught_row": {
            "assistant": "The fort is a strong place built for protection.",
            "label": "TAUGHT", "license": "CC-BY-SA-4.0", "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/Fortification",
            "source": "zeref-self-study-taught", "user": "What is a fort?",
        },
    }
    entries = _chain([taught])
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"consumed_study_event_ids": [entries[0]["hash"]]}))
    proc = _run(entries, state_path=state)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""


def test_selector_fails_closed_on_malformed_consumed_state(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"consumed_study_event_ids": "not-a-list"}))
    proc = _run([], state_path=state)
    assert proc.returncode == 2
    assert proc.stdout == ""
    assert "consumed_study_event_ids" in proc.stderr


def test_selector_skips_event_consumed_by_legacy_fingerprint_only(tmp_path):
    taught = {
        "schema": "zeref-self-study-ledger/v1", "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://en.wikipedia.org/wiki/Fortification",
        "source": "Wikipedia", "license": "CC-BY-SA-4.0", "topic": "fort",
        "confusion_before": 0.3,
        "taught_row": {
            "assistant": "The fort is a strong place built for protection.",
            "label": "TAUGHT", "license": "CC-BY-SA-4.0", "mode": "chat",
            "origin": "https://en.wikipedia.org/wiki/Fortification",
            "source": "zeref-self-study-taught", "user": "What is a fort?",
        },
    }
    entry = _chain([taught])[0]
    event = {
        "event_id": entry["hash"],
        "question": entry["question"],
        "narration": entry["taught_row"]["assistant"],
        "source": entry["source_url"],
        "source_label": entry["source"],
        "license": entry["license"],
        "topic": entry["topic"],
        "confusion": entry["confusion_before"],
    }
    fingerprint = hashlib.sha256(
        json.dumps(event, sort_keys=True, ensure_ascii=False,
                   separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"consumed_study_event_hashes": [fingerprint]}))
    proc = _run([entry], state_path=state)
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout == ""


def test_appetite_and_onyxx_workflows_pass_their_own_consumption_state():
    appetite = (ROOT / ".github" / "workflows" / "zeref-appetite-loop.yml").read_text(encoding="utf-8")
    onyxx = (ROOT / ".github" / "workflows" / "zeref-onyxx-layer.yml").read_text(encoding="utf-8")
    assert "--state-file appetite-data/zeref/appetite-state.json" in appetite
    assert "--state-file onyxx-data/zeref/onyxx-state.json" in onyxx
