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


def _run(entries, raw_override=None):
    raw = raw_override if raw_override is not None else "\n".join(
        json.dumps(x, ensure_ascii=False) for x in entries
    ) + ("\n" if entries else "")
    return subprocess.run(
        [sys.executable, str(SELECTOR)], input=raw, text=True,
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
