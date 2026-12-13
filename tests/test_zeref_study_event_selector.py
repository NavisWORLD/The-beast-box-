"""Only complete, narrated self-study entries may enter Appetite or Onyxx."""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELECTOR = ROOT / "scripts" / "zeref_select_study_event.py"


def test_selector_skips_failed_tail_and_returns_latest_completed_event():
    failed = {
        "status": "narration_failed",
        "question": "What is a moon?",
        "source_url": "https://en.wikipedia.org/wiki/Moon",
        "license": "CC-BY-SA-4.0",
        "hash": "f" * 64,
    }
    taught = {
        "status": "studied",
        "question": "What is a fort?",
        "source_url": "https://en.wikipedia.org/wiki/Fortification",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
        "confusion_before": 0.3,
        "taught_row": {"assistant": "A fort is a strong place built for protection."},
        "hash": "a" * 64,
    }
    later_failed = {**failed, "hash": "b" * 64}
    raw = "\n".join(json.dumps(x) for x in (taught, failed, later_failed)) + "\n"
    proc = subprocess.run(
        [sys.executable, str(SELECTOR)],
        input=raw,
        text=True,
        capture_output=True,
        check=True,
    )
    event = json.loads(proc.stdout)
    assert event == {
        "event_id": "a" * 64,
        "question": "What is a fort?",
        "narration": "A fort is a strong place built for protection.",
        "source": "https://en.wikipedia.org/wiki/Fortification",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
        "confusion": 0.3,
    }


def test_selector_returns_empty_for_no_completed_taught_rows():
    failed = {"status": "search_failed", "question": "x", "hash": "c" * 64}
    proc = subprocess.run(
        [sys.executable, str(SELECTOR)],
        input=json.dumps(failed) + "\n",
        text=True,
        capture_output=True,
        check=True,
    )
    assert proc.stdout == ""
