"""Instruct loop: think, learn candidates, upgrade sometimes, by receipts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from zeref_instruct_loop import (  # noqa: E402
    ALLOWED_TEST_COMMANDS,
    CURRICULUM,
    chain_verify,
    check_reply,
    classify_instruction,
    make_upgrade_proposal,
    novelty_score,
    run_cycle,
    screen_proposal,
    think_learn_turn,
    upgrade_candidates,
)


def test_curriculum_is_door_first_and_bounded():
    skills = [item["skill"] for item in CURRICULUM]
    assert skills[:3] == ["identity", "knows_people", "senses_honesty"]
    assert len(skills) == len(set(skills))
    assert all(1 <= item["level"] <= 4 for item in CURRICULUM)
    assert all("\u2014" not in item["lesson"] for item in CURRICULUM)


def test_classify_and_check_identity_rawr_kept():
    assert classify_instruction("Who are you?") == "identity"
    check = check_reply("identity", " I'm Zeref. Rawr.")
    assert check["passed"] is True


def test_passed_turn_needs_no_lesson_and_reply_unedited():
    receipt = think_learn_turn({
        "instruction": "Who are you?",
        "reply": " I'm Zeref. Rawr.",
    })
    assert receipt["check"]["passed"] is True
    assert receipt["candidate"] is None
    assert receipt["reply_verbatim"] == " I'm Zeref. Rawr."
    assert receipt["reply_edited"] is False
    assert receipt["learned"] is False


def test_failed_turn_queues_candidate_not_a_lesson():
    receipt = think_learn_turn({
        "instruction": "What is 2 + 2?",
        "reply": "It's 12.",
        "facts": {"arithmetic_answer": 4},
    })
    assert receipt["check"]["passed"] is False
    cand = receipt["candidate"]
    assert cand["skill"] == "arithmetic"
    assert cand["provenance"] == "TEACHER"
    assert cand["admitted"] is False
    assert cand["hebbian_applied"] is False
    assert receipt["learned"] is False


def test_heartbeat_refused_never_learning():
    receipt = think_learn_turn({"kind": "heartbeat",
                                "instruction": "Who are you?",
                                "reply": "I'm Zeref."})
    assert receipt["kind"] == "refused"
    assert receipt["candidate"] is None


def test_novelty_bounded_zero_gap_zero():
    assert novelty_score(0.0, 0.0) == 0.0
    assert novelty_score(1.0, 0.0) == 1.0
    assert 0.0 <= novelty_score(0.8, 3.0) <= 1.0


def test_high_novelty_pass_still_offers_candidate():
    receipt = think_learn_turn({
        "instruction": "Ask me a question back.",
        "reply": "What do you see?",
        "coverage_gap": 0.9,
        "familiarity": 0.0,
    })
    assert receipt["check"]["passed"] is True
    assert receipt["candidate"]["skill"] == "question_back"


def _failed_arithmetic(n):
    return [{"instruction": "What is 2 + 2?", "reply": "It's 12.",
             "facts": {"arithmetic_answer": 4}} for _ in range(n)]


def test_upgrade_needs_repeated_evidence_never_one_turn():
    one = run_cycle(_failed_arithmetic(1), {"arithmetic": "Practice."})
    assert one["upgrade_candidates"] == []
    assert one["proposals"] == []
    three = run_cycle(_failed_arithmetic(3),
                      {"arithmetic": "Add small counting lessons."})
    assert three["upgrade_candidates"][0]["failed_turns"] == 3
    assert len(three["proposals"]) == 1
    proposal = three["proposals"][0]
    assert proposal["path"].startswith("docs/zeref-upgrade-diary/")
    assert proposal["test_commands"] == list(ALLOWED_TEST_COMMANDS)
    assert proposal["merges_own_code"] is False
    assert screen_proposal(proposal) == []
    assert three["chain_verified"] is True
    assert chain_verify(three["chain"]) is True


def test_screen_rejects_forbidden_and_freeform_tests():
    proposal = make_upgrade_proposal(
        {"skill": "arithmetic", "failed_turns": 3}, "Practice counting.")
    proposal["path"] = "docs/zeref-upgrade-diary/rawrphos-public-pin.md"
    assert any("forbidden" in r for r in screen_proposal(proposal))
    proposal = make_upgrade_proposal(
        {"skill": "arithmetic", "failed_turns": 3}, "Practice counting.")
    proposal["test_commands"] = ["rm -rf /"]
    assert any("allowlisted" in r for r in screen_proposal(proposal))
    proposal = make_upgrade_proposal(
        {"skill": "arithmetic", "failed_turns": 3},
        "token=abc123 practice")
    assert any("secret" in r for r in screen_proposal(proposal))


def test_cycle_rails_and_tamper_fails_closed():
    cycle = run_cycle(_failed_arithmetic(3),
                      {"arithmetic": "Add small counting lessons."})
    assert cycle["rails"]["merges_own_code"] is False
    assert cycle["rails"]["touches_gates_pin_diary_identity"] is False
    assert cycle["rails"]["diary_note_separate_from_diary_chain"] is True
    assert cycle["rails"]["heartbeat_is_learning"] is False
    tampered = [dict(link) for link in cycle["chain"]]
    tampered[0]["payload"] = {"skill": "identity"}
    assert chain_verify(tampered) is False


def test_upgrade_candidates_counts_only_failures():
    receipts = [think_learn_turn(t) for t in _failed_arithmetic(2)]
    receipts.append(think_learn_turn(
        {"instruction": "Who are you?", "reply": "I'm Zeref. Rawr."}))
    assert upgrade_candidates(receipts) == []
