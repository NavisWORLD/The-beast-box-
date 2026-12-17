import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_select_study_event as selector


def make_entry(status="studied", label="TAUGHT", source_url="https://en.wikipedia.org/wiki/Nap", license_name="CC-BY-SA-4.0"):
    question = "What is the napping?"
    answer = "The napping is a short period of sleep."
    row = {
        "assistant": answer,
        "label": label,
        "license": license_name,
        "mode": "chat",
        "origin": source_url,
        "source": "zeref-self-study-taught",
        "user": question,
    }
    entry = {
        "schema": "zeref-self-study-ledger/v1",
        "status": status,
        "question": question,
        "topic": "napping",
        "source_url": source_url,
        "source": "Wikidata" if license_name == "CC0-1.0" else "Wikipedia",
        "license": license_name,
        "taught_row": row,
        "confusion_before": 0.8,
        "prev": "genesis",
    }
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode("utf-8")).hexdigest()
    entry["id"] = entry["hash"][:16]
    return entry


def test_selects_complete_verified_taught_event():
    entry = make_entry()
    verified = selector.verified_entries([json.dumps(entry)])
    event = selector.select_event(verified)
    assert event is not None
    assert event["event_id"] == entry["hash"]
    assert event["topic"] == "napping"


def test_failed_or_non_taught_rows_are_never_selected():
    failed = make_entry(status="narration_failed")
    wrong_label = make_entry(label="DRAFT")
    assert selector.select_event([failed, wrong_label]) is None


def test_untrusted_source_host_is_never_selected():
    entry = make_entry(source_url="https://example.com/wiki/Nap")
    assert selector.select_event([entry]) is None


def test_tampered_ledger_fails_closed():
    entry = make_entry()
    entry["taught_row"]["assistant"] = "Changed after hashing."
    try:
        selector.verified_entries([json.dumps(entry)])
    except ValueError:
        pass
    else:
        raise AssertionError("tampered ledger was accepted")


def test_selects_verified_cc0_wikidata_event():
    entry = make_entry(
        source_url="https://www.wikidata.org/wiki/Q123",
        license_name="CC0-1.0",
    )
    verified = selector.verified_entries([json.dumps(entry)])
    event = selector.select_event(verified)
    assert event is not None
    assert event["source"] == "https://www.wikidata.org/wiki/Q123"
    assert event["license"] == "CC0-1.0"


def test_cc0_license_cannot_be_paired_with_untrusted_host():
    entry = make_entry(
        source_url="https://example.com/wiki/Q123",
        license_name="CC0-1.0",
    )
    assert selector.select_event([entry]) is None


def test_source_label_must_match_the_license_domain():
    entry = make_entry(
        source_url="https://www.wikidata.org/wiki/Q123",
        license_name="CC0-1.0",
    )
    entry["source"] = "Wikipedia"
    entry.pop("hash", None)
    entry["hash"] = hashlib.sha256(
        selector.canonical(entry).encode("utf-8")
    ).hexdigest()
    assert selector.select_event([entry]) is None
