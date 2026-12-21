from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return (ROOT / path).read_text(encoding="utf-8")


def test_taught_rows_join_006_mix_validated_only():
    corpus = read("scripts/zeref_chat_corpus.py")
    assert '("evidence/zeref-growing-self-study/dialogue.jsonl",0.02,1)' in corpus
    assert "validate_self_study_row" in corpus


def test_one_study_clock_not_two():
    auto_learn = read(".github/workflows/zeref-auto-learn.yml")
    executable = "\n".join(
        line for line in auto_learn.splitlines()
        if not line.lstrip().startswith("#")
    )
    assert "cron:" not in executable
    assert "workflow_dispatch:" in executable
    assert "uses: ./.github/workflows/zeref-self-study.yml" in executable


def test_appetite_schedule_does_not_race_study_slot():
    appetite = read(".github/workflows/zeref-appetite-loop.yml")
    assert "'47 14,16,18,20,22,0 * * *'" in appetite
    assert "'17 14,16,18,20,22,0 * * *'" not in appetite


def test_idle_teachers_always_leave_a_receipt():
    script = read("apps/beastbox-cloud/scripts/idle-teacher-lessons.mjs")
    workflow = read(".github/workflows/zeref-idle-teachers.yml")
    assert "zeref-idle-teacher-receipt/v1" in script
    assert "skipped:no_teacher_key" in script
    assert "skipped:no_azure_storage" in script
    assert "no_lessons_stored" in script
    assert "zeref-idle-teachers-${{ github.run_id }}" in workflow


def test_idle_teacher_receipt_names_the_rejection_stage():
    script = read("apps/beastbox-cloud/scripts/idle-teacher-lessons.mjs")
    router = read("apps/beastbox-cloud/lib/companion/teacher-router.mjs")
    # Counts per stage and exact HTTP status, never a bare stored=0.
    for field in ("counts", "errors", "screen_reasons", "models_tried",
                  "dead_models", "last_error", "hint", "storage_target"):
        assert field in script, field
    # The ranked walk must reach a working fallback below failing models.
    assert "teacherAttemptOrder" in script
    assert "teacherAttemptOrder" in router
    assert "order.slice(0,3)" not in script
    # Teachers stay labeled, never beast voice; screen stays in the path.
    assert "TEACHER_NOT_BEAST_VOICE" in script
    assert "SHARED_TEACHER_AUTO" in script
    assert "screenText(reply)" in script
