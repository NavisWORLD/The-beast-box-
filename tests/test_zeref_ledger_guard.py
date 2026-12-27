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
