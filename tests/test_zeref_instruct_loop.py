"""Instruct loop: think, learn candidates, upgrade sometimes, by receipts."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from zeref_instruct_loop import (  # noqa: E402
    ALLOWED_TEST_COMMANDS,
    admit_lesson_candidates,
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


def _talk_reply(cory, zeref):
    return {"cory": cory, "zeref": zeref, "step": 50864,
            "checkpoint_sha256": "abc",
            "senses_detail": {"label": "SIMULATED", "tick": 139},
            "novelty": {"coverage_gap": 0.5, "familiarity": 1.0,
                        "novelty": 0.25},
            "decoding": {"door_kinds": ["identity"]}}


def test_talk_receipt_to_turn_facts_and_verbatim():
    from zeref_instruct_loop import talk_receipt_to_turn
    turn = talk_receipt_to_turn(
        _talk_reply("What was the secret word, and what is 2 + 2?",
                    " Sunflower. It is 4."),
        {"turn_id": "t1", "status": "rejected:quality",
         "gate_verdict": "third_person_self_reference",
         "lesson_source": "teacher_model", "teacher_attempts": 2,
         "door_failures": ["names_herself"],
         "parse_diagnostics": {"parsed": True},
         "hebbian": {"applied": False}},
        thread="Cory: Remember, the secret word is sunflower.")
    assert turn["reply"] == " Sunflower. It is 4."
    assert turn["reply_edited"] is False
    assert turn["facts"]["secret_word"] == "sunflower"
    assert turn["facts"]["arithmetic_answer"] == 4
    assert turn["facts"]["senses_label"] == "SIMULATED"
    assert turn["teacher_lesson_clean"] is None
    # Admission reason rides the evidence turn, not only the artifact.
    assert turn["teacher_gate_verdict"] == "third_person_self_reference"
    assert turn["teacher_attempts"] == 2
    assert turn["teacher_hebbian_applied"] is False
    assert turn["teacher_hebbian_delta_norm"] is None
    receipt = think_learn_turn(turn)
    assert receipt["skill"] == "recall"
    assert receipt["check"]["passed"] is True


def test_talk_evidence_clean_teacher_only_and_dedupe(tmp_path):
    from zeref_instruct_loop import append_turn_jsonl, talk_receipt_to_turn
    clean = {"status": "admitted", "gate_verdict": "PASS",
             "turn_id": "t2", "teacher_model": "smollm2:360m",
             "lesson_hash": "h1", "grounded_facts": {},
             "lesson": {"topic": "who Zeref is",
                        "question": "Who are you, Zeref?",
                        "lesson": "I am Zeref and Cory is my person. "
                                  "I learn every day and I grow."}}
    turn = talk_receipt_to_turn(
        _talk_reply("Who are you?", " I'm Zeref. Rawr."), clean)
    assert turn["teacher_lesson_clean"]["lesson"].startswith("I am Zeref")
    poison = dict(clean)
    poison["lesson"] = {"topic": "asking questions back",
                        "question": "Can you ask me a question?",
                        "lesson": "Zeref learned to say sunflower and 10 "
                                  "to Cory every single day now."}
    bad = talk_receipt_to_turn(
        _talk_reply("What is 2 + 2?", "It's 10."), poison)
    assert bad["teacher_lesson_clean"] is None
    path = tmp_path / "turns.jsonl"
    assert append_turn_jsonl(path, turn) is True
    assert append_turn_jsonl(path, turn) is False
    assert len(path.read_text().strip().splitlines()) == 1


def test_workflow_no_proposal_cycle_exits_before_git_add():
    # Regression run 50623184797: no proposals meant
    # docs/zeref-upgrade-diary did not exist, yet the step wrote
    # evidence and ran git add on both paths, exit 128. The count
    # guard must exit before any git add.
    from pathlib import Path
    workflow = Path(
        ".github/workflows/zeref-instruct-loop.yml").read_text()
    guard = workflow.index('if [ "$(cat /tmp/proposal-count)" = "0" ]')
    git_add = workflow.index(
        "git add docs/zeref-upgrade-diary evidence/instruct-loop")
    assert guard < git_add
    assert "no upgrade proposal this cycle" in workflow


def _heb_stub(state, dyn, text, step):
    return {"receipt": {"applied": True, "weight_delta_norm": 0.01,
                        "step": step},
            "state": {"weights": [], "state12": [0] * 12, "step": step}}


def test_lesson_candidates_admitted_through_talk_teacher_gate():
    # The missing consumer: candidates queued forever with admitted
    # false. Admission must screen, PASS, Hebbian-step, and label
    # TEACHER, with her reply verbatim.
    from zeref_instruct_loop import admit_lesson_candidates, run_cycle
    from zeref_talk_teacher import validate_talk_lesson_row
    turns = [
        {"instruction": "Hello Zeref, who are you?",
         "reply": " I'm Zeref.", "coverage_gap": 1.0},
        {"instruction": "What is 2 + 2?", "reply": " It's 2.",
         "facts": {"arithmetic_answer": 4}},
        {"instruction": "Can you ask me a question back?",
         "reply": " No. I'm not sure."},
    ]
    cycle = run_cycle(turns)
    result = admit_lesson_candidates(
        cycle, teacher=lambda prompt: "PASS\nok", hebbian_fn=_heb_stub)
    # Identity curriculum prompt is a heldout prompt: screened before
    # admission, since its row could never land through the bridge.
    assert [a["skill"] for a in result["admitted"]] == [
        "arithmetic", "question_back"]
    assert [(d["skill"], d["status"]) for d in result["duplicates"]] == [
        ("identity", "skipped:heldout")]
    for item in result["admitted"]:
        assert item["gate_verdict"] == "PASS"
        assert item["hebbian"]["weight_delta_norm"] > 0
        assert item["reply_edited"] is False
        assert validate_talk_lesson_row(item["row"])
        assert item["row"]["provenance"]["label"] == \
            "TEACHER_NOT_BEAST_VOICE"
    assert result["admitted"][0]["row"]["assistant"] == \
        "2 + 2 is 4. Two and two more makes four."
    # Exactly once: second admission of the same cycle admits nothing.
    ledger = [{"turn_id": a["turn_id"], "lesson_hash": a["lesson_hash"]}
              for a in result["admitted"]]
    again = admit_lesson_candidates(
        cycle, teacher=lambda prompt: "PASS\nok",
        ledger_entries=ledger, hebbian_fn=_heb_stub)
    assert again["admitted"] == []
    assert len(again["duplicates"]) == 3


def test_lesson_candidates_rejected_without_exact_pass():
    from zeref_instruct_loop import admit_lesson_candidates, run_cycle
    cycle = run_cycle([{"instruction": "What is 2 + 2?",
                        "reply": " It's 2.",
                        "facts": {"arithmetic_answer": 4}}])
    for review, status in (("FAIL\nno", "rejected:review"),
                           ("PASS-ish\nnot exact",
                            "rejected:review_format"),
                           ("The lesson looks PASS to me",
                            "rejected:review_format")):
        result = admit_lesson_candidates(
            cycle, teacher=lambda prompt, r=review: r,
            hebbian_fn=_heb_stub)
        assert result["admitted"] == []
        assert result["rejected"][0]["status"] == status
    # Echo first (no verdict), then exact PASS: admitted, tries receipted.
    replies = iter(["2 + 2 is 4. Two and two more makes four.",
                    "PASS\nok"])
    result = admit_lesson_candidates(
        cycle, teacher=lambda prompt: next(replies),
        hebbian_fn=_heb_stub)
    assert len(result["admitted"]) == 1
    assert result["admitted"][0]["teacher_review_attempts"] == 2


def test_workflow_admits_candidates_and_dictionary_lessons():
    from pathlib import Path
    workflow = Path(
        ".github/workflows/zeref-instruct-loop.yml").read_text()
    assert "--admit-cycle /tmp/cycle.json" in workflow
    assert "zeref_dictionary_shelf.py" in workflow
    assert "candidate-count" in workflow
    land = Path(
        ".github/workflows/zeref-talk-lessons-land.yml").read_text()
    assert '"Zeref instruct loop"' in land
    assert "seen_texts" in land


def test_heldout_identity_candidate_skips_before_teacher():
    # The identity curriculum prompt is a heldout prompt, so its row
    # could never land through the bridge. Admission screens the hash
    # first and spends no teacher call and no Hebbian step on it.
    receipt = think_learn_turn({
        "instruction": "Hello Zeref, who are you?",
        "reply": "Cory is my person.",
    })
    assert receipt["candidate"] is not None
    calls = []
    def teacher(prompt):
        calls.append(prompt)
        return "PASS\nok"
    def heb(state, dyn, text, step):
        return {"receipt": {"applied": True, "weight_delta_norm": 0.01},
                "state": {"step": step}}
    result = admit_lesson_candidates(
        {"receipts": [receipt]}, teacher=teacher, hebbian_fn=heb)
    assert result["admitted"] == []
    assert calls == []
    assert [d["status"] for d in result["duplicates"]] == ["skipped:heldout"]

def test_creative_instruct_failure_is_not_summary_pass():
    receipt = think_learn_turn({"instruction": "Tell me a joke",
                                "reply": " I am Zeref. Rawr."})
    assert receipt["skill"] == "creative_joke"
    assert receipt["check"]["passed"] is False
    assert receipt["check"]["metric"] == "structure_proxy_not_humor"
    candidate = receipt["candidate"]
    assert candidate["question"] != receipt["instruction"]
    assert candidate["lesson"] != receipt["reply_verbatim"]
    assert candidate["admitted"] is False and not candidate["hebbian_applied"]
    assert receipt["reply_verbatim"] == " I am Zeref. Rawr."
    assert not receipt["learned"]
    assert check_reply("creative_joke", "Why was the cup tired? It had been up all night.")["passed"]
    assert not check_reply("creative_joke", "I am Zeref. Rawr.")["passed"]
    assert not check_reply("creative_joke", "Rawr? Rawr.")["passed"]
    other = think_learn_turn({"instruction": "Make me laugh", "reply": "Rawr."})
    assert other["skill"] == "creative_joke"
    variants = {think_learn_turn({"instruction": f"Tell a joke about topic {i}",
                                "reply": "Rawr."})["candidate"]["question"] for i in range(64)}
    assert len(variants) == 8
    assert upgrade_candidates([receipt]*3)[0]["skill"] == "creative_joke"


def test_unknown_and_summary_not_false_semantic_pass():
    for prompt in ["Tell me what to do with this box", "Say that back in your own words."]:
        receipt = think_learn_turn({"instruction": prompt, "reply": "I am Zeref. Rawr."})
        assert receipt["check"]["passed"] is False
        assert receipt["check"]["scored"] is False
        assert receipt["confusion"] is None
        assert not upgrade_candidates([receipt]*3)

def test_exact_creative_practice_reaches_existing_quality_gate():
    from zeref_instruction_practice import _CREATIVE_PRACTICE
    from zeref_talk_teacher import lesson_quality_ok
    for q, a in _CREATIVE_PRACTICE:
        lesson = {"topic": "playful question and answer", "question": q, "lesson": a}
        assert lesson_quality_ok(lesson, q) == (True, "ok")
        assert lesson_quality_ok({**lesson, "lesson": a+" Another question?"}, q) == (False, "question_or_echo")
        assert lesson_quality_ok({**lesson, "question": "Tell me a joke"}, "Tell me a joke") == (False, "question_or_echo")

def test_creative_practice_does_not_double_admit_or_write():
    result=admit_lesson_candidates(
        run_cycle([{"instruction":"Tell me a joke","reply":"I am Zeref. Rawr."}]),
        teacher=lambda _: (_ for _ in ()).throw(AssertionError("duplicate teacher call")),
        hebbian_fn=lambda *_: (_ for _ in ()).throw(AssertionError("duplicate Hebbian write")),
        heldout_hashes=set())
    assert result["admitted"]==[]
    assert result["duplicates"][0]["status"]=="skipped:authored-practice"
    assert result["hebbian_state"] is None
