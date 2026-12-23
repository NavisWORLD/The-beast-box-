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
