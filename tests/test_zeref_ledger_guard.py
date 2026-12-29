import json
from pathlib import Path

from scripts.zeref_ledger_guard import (
    DIALOGUE_REL,
    TALK_LESSONS_REL,
    count_taught_lessons,
    count_taught_talk_lessons,
    enforce_pin_advance_guard,
)


def _write(root: Path, rel: Path, rows):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows))


def test_taught_lessons_include_screened_talk_bridge_rows(tmp_path):
    _write(tmp_path, DIALOGUE_REL, [{"source": "zeref-lessons-006"}] * 3)
    _write(tmp_path, TALK_LESSONS_REL, [
        {"label": "TAUGHT", "source": "zeref-talk-teacher"},
        {"label": "TAUGHT", "source": "zeref-talk-teacher"},
        {"label": "OTHER", "source": "zeref-talk-teacher"},
    ])
    assert count_taught_talk_lessons(tmp_path) == 2
    assert count_taught_lessons(tmp_path) == 5


def test_talk_lesson_growth_allows_pin_advance(tmp_path):
    _write(tmp_path, DIALOGUE_REL, [{"source": "zeref-lessons-006"}] * 6485)
    _write(tmp_path, TALK_LESSONS_REL, [{"label": "TAUGHT"}] * 205)
    previous = {"S_lived": 1603, "S_taught_lessons": 6485,
                "S_taught_self_study": 2, "R_pin": 57264}
    current = {"S_lived": 1603,
               "S_taught_lessons": count_taught_lessons(tmp_path),
               "S_taught_self_study": 2, "R_pin": 57584}
    assert current["S_taught_lessons"] == 6690
    assert enforce_pin_advance_guard(previous, current) == 205


def test_world_onboarding_ledger_counts_verified_unique_taught_rows(tmp_path):
    import hashlib
    from scripts.zeref_ledger_guard import WORLD_ONBOARDING_REL
    rows = [
        {"label": "TAUGHT", "source": "zeref-world-onboarding-001",
         "split": "train", "license": "original", "user": f"Question {i}",
         "assistant": f"Answer {i}"} for i in range(96)
    ]
    _write(tmp_path, DIALOGUE_REL, [{"source": "zeref-lessons-006"}] * 6485)
    _write(tmp_path, TALK_LESSONS_REL, [{"label": "TAUGHT"}] * 205)
    _write(tmp_path, WORLD_ONBOARDING_REL, rows)
    path = tmp_path / WORLD_ONBOARDING_REL
    path.with_name("manifest.json").write_text(json.dumps({
        "schema": "zeref-world-onboarding/v1", "heldout_loaded_for_training": False,
        "train_rows": 96, "sha256": hashlib.sha256(path.read_bytes()).hexdigest()
    }))
    assert count_taught_lessons(tmp_path) == 6786
    old = {"S_lived": 1603, "S_taught_lessons": 6690,
           "S_taught_self_study": 2, "R_pin": 58864}
    new = dict(old, S_taught_lessons=count_taught_lessons(tmp_path), R_pin=59184)
    assert enforce_pin_advance_guard(old, new) == 96


def test_world_onboarding_ledger_refuses_altered_or_duplicate_sources(tmp_path):
    import hashlib
    import pytest
    from scripts.zeref_ledger_guard import WORLD_ONBOARDING_REL, PromotePinError
    row = {"label": "TAUGHT", "source": "zeref-world-onboarding-001",
           "split": "train", "license": "original", "user": "Question",
           "assistant": "Answer"}
    path = tmp_path / WORLD_ONBOARDING_REL
    _write(tmp_path, WORLD_ONBOARDING_REL, [row])
    with pytest.raises(PromotePinError):
        count_taught_lessons(tmp_path)
    manifest = {"schema": "zeref-world-onboarding/v1", "heldout_loaded_for_training": False,
                "train_rows": 1, "sha256": "0" * 64}
    path.with_name("manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PromotePinError):
        count_taught_lessons(tmp_path)
    _write(tmp_path, WORLD_ONBOARDING_REL, [row, row])
    manifest.update(train_rows=2, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    path.with_name("manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(PromotePinError):
        count_taught_lessons(tmp_path)
