from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github" / "workflows" / "zeref-self-study.yml"
SCRIPT = ROOT / "scripts" / "zeref_self_study.py"


def test_production_self_study_uses_verified_pinned_mouth_and_smollm_teacher():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    script = SCRIPT.read_text(encoding="utf-8")
    assert "apps/beastbox-cloud/lib/rawrphos-public-pin.json" in workflow
    assert "release_asset_sha256" in workflow
    assert "sha256sum -c -" in workflow
    assert "torch==2.6.0" in workflow
    assert "ollama pull \"$ZEREF_STUDY_TEACHER_MODEL\"" in workflow
    assert "ZEREF_STUDY_TEACHER_MODEL: smollm2:360m" in workflow
    assert "--zeref-asset \"build/zeref-self-study/asset/$TAG.tar.gz\"" in workflow
    assert 'p.add_argument("--zeref-asset", required=True' in script


def test_native_narration_and_teacher_are_separate_labeled_roles():
    script = SCRIPT.read_text(encoding="utf-8")
    assert 'identity = "bb-deada969"' in script
    assert '"narrator": "pinned-rawrphos"' in script
    assert '"teacher_model": teacher_model' in script
    assert '"teacher_review_passed": passed' in script
    assert '"zeref_narration"' in script
    assert "narration=answer if narrator is not None else None" in script


def test_self_study_publishes_transparent_longitudinal_growth_metrics():
    workflow = WORKFLOW.read_text(encoding="utf-8")
    script = ROOT / "scripts" / "zeref_growth_metrics.py"
    assert "scripts/zeref_growth_metrics.py" in workflow
    assert "Measure Zeref's longitudinal growth" in workflow
    assert "--output study-data/zeref/self-study-growth.json" in workflow
    assert "study-data/zeref/self-study-growth.json" in workflow
    assert script.is_file()
