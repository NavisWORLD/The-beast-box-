from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "zeref-self-study-land.yml"


def test_self_study_landing_uses_shallow_checkout_and_timeout():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "timeout-minutes: 10" in text
    assert "fetch-depth: 1" in text
    assert "fetch-depth: 0" not in text


def test_self_study_landing_keeps_review_and_heldout_gates():
    text = WORKFLOW.read_text(encoding="utf-8")
    assert "evidence/zeref-self-study/heldout-hashes.json" in text
    assert "git diff --exit-code -- evidence/zeref-self-study/heldout-hashes.json" in text
    assert "Human review required; this workflow never merges." in text
    assert "from zeref_study_quality import is_valid_narration, is_valid_zeref_narration, topic_from_answer, topic_from_prompt" in text
    assert "bad_narration" in text


def _run_embedded_screen(tmp_path, rows, heldout, main=()):
    import hashlib
    import json
    import subprocess
    import sys
    import textwrap

    tmp_path.mkdir(parents=True, exist_ok=True)
    for name in ("zeref_study_quality.py", "zeref_self_study_training.py", "zeref_license_registry.py"):
        (tmp_path / name).write_bytes((ROOT / "scripts" / name).read_bytes())
    workflow = WORKFLOW.read_text(encoding="utf-8")
    script = textwrap.dedent(workflow.split("cat > /tmp/screen.py <<'PYEOF'\n", 1)[1].split("PYEOF", 1)[0])
    script = script.replace('"/tmp/', '"' + str(tmp_path) + '/').replace('"/tmp"', '"' + str(tmp_path) + '"')
    (tmp_path / "screen.py").write_text(script, encoding="utf-8")
    (tmp_path / "zeref").mkdir()
    (tmp_path / "zeref/self-study-rows.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    (tmp_path / "dialogue-main.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in main), encoding="utf-8")
    if heldout is not None:
        (tmp_path / "heldout-hashes.json").write_text(json.dumps({
            "hashes": heldout,
            "oracle_sha256": hashlib.sha256(b"synthetic test screen").hexdigest(),
            "oracle_unique_normalized": len(set(heldout)),
        }), encoding="utf-8")
    return subprocess.run([sys.executable, str(tmp_path / "screen.py")],
                          cwd=tmp_path, capture_output=True, text=True)


def _recovery_row():
    import hashlib
    answer = "Caterpillar larvae feed on leaves before becoming butterflies."
    return {
        "user": "What does caterpillar mean?",
        "assistant": answer,
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
        "origin": "https://en.wiktionary.org/wiki/caterpillar",
        "source": "zeref-self-study-taught",
        "narrator": "teacher-recovery",
        "speaker_label": "TEACHER_NOT_BEAST_VOICE",
        "narration_provenance": {
            "narrator": "teacher-recovery",
            "speaker_label": "TEACHER_NOT_BEAST_VOICE",
            "teacher_model": "smollm2:360m",
            "teacher_reply": "Caterpillar larvae feed on leaves before becoming butterflies.",
            "teacher_review": "PASS\nSupported.",
            "teacher_review_passed": True,
            "source_excerpt": "A caterpillar is a larva; caterpillars often eat leaves.",
            "narration_attempts": [{"attempt": 1, "reply": "It's a flower."}],
            "recovery": {
                "speaker_label": "TEACHER_NOT_BEAST_VOICE",
                "candidate": answer,
                "candidate_sha256": hashlib.sha256(answer.encode()).hexdigest(),
                "candidate_admitted": True,
            },
        },
    }


def test_teacher_recovery_lands_when_only_second_narration_validator_passes(tmp_path):
    import hashlib
    import json
    from scripts.zeref_study_quality import is_valid_narration, is_valid_zeref_narration

    row = _recovery_row()
    answer = row["assistant"]
    assert not is_valid_narration("caterpillar", answer)
    assert is_valid_zeref_narration("caterpillar", answer, row["narration_provenance"]["source_excerpt"])
    invalid = dict(row, speaker_label="wrong")
    result = _run_embedded_screen(tmp_path, [row, row, invalid],
                                  [hashlib.sha256(b"unrelated heldout").hexdigest()])
    assert result.returncode == 0, result.stderr
    assert "clean=1 held=1" in result.stdout
    assert "bad_narration=1" in result.stdout
    assert "duplicate-in-source-batch" in result.stdout
    assert [json.loads(line) for line in (tmp_path / "clean.jsonl").read_text().splitlines()] == [row]


def test_teacher_recovery_still_rejects_heldout_and_existing_rows(tmp_path):
    import hashlib
    row = _recovery_row()
    heldout = hashlib.sha256(b"what does caterpillar mean").hexdigest()
    result = _run_embedded_screen(tmp_path / "heldout", [row], [heldout])
    assert result.returncode == 0, result.stderr
    assert "clean=0 held=1" in result.stdout
    assert "HELD heldout-overlap" in result.stdout
    assert "what does caterpillar mean" not in result.stdout.lower()
    result = _run_embedded_screen(tmp_path / "existing", [row], ["a" * 64], main=[row])
    assert result.returncode == 0, result.stderr
    assert "clean=0" in result.stdout


def test_teacher_recovery_fails_closed_for_missing_empty_or_invalid_heldout_screen(tmp_path):
    for name, screen in (("missing", None), ("empty", []), ("invalid", ["invalid"])):
        path = tmp_path / name
        result = _run_embedded_screen(path, [_recovery_row()], screen)
        assert result.returncode != 0
        assert not (path / "clean.jsonl").exists()
