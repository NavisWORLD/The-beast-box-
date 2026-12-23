import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_growth_metrics import source_term_coverage, summarize


def _entry(topic, answer, source, review, stamp, checkpoint="a" * 64):
    return {
        "id": stamp,
        "ts": stamp,
        "topic": topic,
        "source_url": "https://example.org/topic",
        "status": "studied" if review else "narration_failed",
        "zeref_narration": answer,
        "narration_provenance": {
            "narrator": "pinned-rawrphos",
            "source_excerpt": source,
            "teacher_review_passed": review,
            "checkpoint_sha256": checkpoint,
        },
    }


def test_source_term_coverage_is_a_lexical_proxy_not_a_truth_score():
    source = "Photosynthesis converts light energy into chemical energy in plants."
    answer = "Photosynthesis turns light into stored chemical energy for plants."
    score = source_term_coverage(answer, source)
    assert score is not None
    assert 0.0 < score < 1.0
    assert source_term_coverage("", "") is None


def test_growth_summary_separates_attempts_reviews_and_repeated_topic_retention():
    source = "Photosynthesis converts light energy into chemical energy in plants."
    entries = [
        _entry("photosynthesis", "Photosynthesis uses light energy.", source, False, "one"),
        _entry(
            "photosynthesis",
            "Photosynthesis converts light into chemical energy for plants.",
            source,
            True,
            "two",
        ),
        {
            "topic": "unrelated",
            "zeref_narration": "A template response.",
            "narration_provenance": {"narrator": "template"},
        },
    ]
    result = summarize(entries)
    assert result["counts"]["ledger_entries"] == 3
    assert result["counts"]["native_attempts"] == 2
    assert result["counts"]["teacher_reviews"] == 2
    assert result["counts"]["teacher_review_passes"] == 1
    assert result["counts"]["comparable_topic_trajectories"] == 1
    trajectory = result["trajectories"][0]
    assert trajectory["review_transition"] == "fail_to_pass"
    assert trajectory["revisit_source_term_coverage"] is not None
    assert result["measurement_policy"]["teacher_review_is_not_ground_truth"] is True


def test_different_checkpoint_or_source_does_not_claim_comparable_growth():
    first = _entry("moon", "The moon reflects sunlight.", "The moon reflects sunlight.", False, "one")
    second = _entry("moon", "The moon reflects sunlight at night.", "The moon reflects sunlight.", True, "two", checkpoint="b" * 64)
    result = summarize([first, second])
    assert result["counts"]["comparable_topic_trajectories"] == 0


def test_growth_metrics_refuse_a_broken_or_unhashed_ledger():
    import pytest
    from zeref_growth_metrics import verify_ledger

    with pytest.raises(ValueError, match="hash chain broken"):
        verify_ledger([{"id": "bad", "prev": "wrong"}])
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_ledger([{"id": "bad", "prev": "genesis", "hash": "bad"}])
    assert verify_ledger([]) is True
