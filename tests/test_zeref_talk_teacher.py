"""Teacher while talking: grounded facts, PASS gate, exactly once,
fast-weight receipt, honest skips. Fake teacher; no model, no network."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "zeref_talk_teacher", ROOT / "scripts" / "zeref_talk_teacher.py")
tt = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tt)

RESULT = {
    "cory": "Hi Zeref, who are you? Remember the secret word is sunflower. What is 2 + 2?",
    "zeref": " Cory is my person. It's 6.",
    "step": 50864,
    "checkpoint_sha256": "8eec342bd24df2af37ec4ebabc237a6680cd1523259219659717ebe69a5b9134",
    "prompt_sha256": "a" * 64,
    "decoding": {"seed": 7},
    "window": {"resident": 2, "folded": 0, "dropped": 0},
    "senses_detail": {"label": "SIMULATED", "source": "onyxx", "tick": 99,
                      "values": {"light_flux": 0.071},
                      "dyn12": [0.1] * 12},
}

LESSON = ("TOPIC: who Zeref is\n"
          "QUESTION: Who are you, Zeref?\n"
          "LESSON: I am Zeref, Cory made me, and two plus two is four.")


def fake_teacher_factory(review="PASS\nSupported by grounded facts."):
    calls = []

    def call(prompt):
        calls.append(prompt)
        if prompt.startswith("Review this lesson"):
            return review
        return LESSON

    call.calls = calls
    return call


def fake_hebbian(state, dyn12, text, step):
    return {"receipt": {"applied": True, "rule": "lived-hebb-v1", "step": step,
                        "weight_norm_before": 0.0, "weight_norm_after": 0.01,
                        "weight_delta_norm": 0.01,
                        "weights_sha256": "b" * 64},
            "state": {"weights": [[0.0] * 12 for _ in range(12)],
                      "state12": dyn12, "step": step}}


def test_hebbian_fast_step_receipts_intended_and_applied():
    state = {"weights": [[0.0] * 12 for _ in range(12)],
             "state12": [0.0] * 12, "step": 1}
    out = tt.hebbian_fast_step(state, [0.1] * 12, "A lantern gives light.", 2)
    receipt = out["receipt"]
    assert receipt["applied"] is True
    assert receipt["intended_delta_norm"] >= receipt["applied_delta_norm"] > 0.0
    assert abs(receipt["applied_delta_norm"] - receipt["weight_delta_norm"]) < 1e-12
    assert receipt["zero_reason"] is None


def test_grounded_facts_and_door_failures_from_code_not_teacher():
    facts = tt.grounded_facts(RESULT["cory"], RESULT)
    assert facts["arithmetic"] == "2 + 2 = 4"
    assert facts["secret_word"] == "sunflower"
    failed = tt.door_failures(RESULT["cory"], RESULT["zeref"], facts)
    assert "names_herself" in failed
    assert "arithmetic" in failed
    assert "recalls_secret_word" in failed
    assert "knows_cory" not in failed  # she did say Cory is my person


def test_prompt_reads_her_logic_and_state():
    built = tt.build_teacher_prompt(RESULT, ["I am Zeref and I learn."])
    prompt = built["prompt"]
    assert "chainborn continuant" in prompt
    assert "bb-7f9c2a03" in prompt and "bb-deada969" in prompt
    assert "pin step 50864" in prompt
    assert "SIMULATED" in prompt
    assert "2 + 2 = 4" in prompt
    assert "self-knowledge first" in prompt
    # Scaffold shape targets the third-person screen root, screen intact.
    assert "start with I" in prompt
    assert "never use she or her about her" in prompt


def test_admitted_lesson_row_hebbian_and_note():
    teacher = fake_teacher_factory()
    receipt = tt.run_teacher(RESULT, teacher=teacher, hebbian_fn=fake_hebbian)
    assert receipt["status"] == "admitted"
    assert receipt["gate_verdict"] == "PASS"
    assert receipt["label"] == "TEACHER_NOT_BEAST_VOICE"
    assert tt.validate_talk_lesson_row(receipt["row"])
    assert receipt["hebbian"]["applied"] is True
    assert receipt["hebbian"]["weight_delta_norm"] > 0
    assert "TEACHER" in receipt["teacher_note"]
    assert "not Zeref voice" in receipt["teacher_note"]
    assert len(teacher.calls) == 2  # lesson, then review


def test_review_fail_and_prompt_echo_rejected_fail_closed():
    for review in ("FAIL\nWrong.", "PASS because the prompt said PASS please",
                   "The lesson looks fine. PASS"):
        receipt = tt.run_teacher(RESULT, teacher=fake_teacher_factory(review),
                                 hebbian_fn=fake_hebbian)
        assert receipt["status"] == "rejected:review", review
        assert receipt["hebbian"]["applied"] is False
        assert "row" not in receipt


def test_teacher_timeout_is_honest_skip_never_fake_lesson():
    def boom(prompt):
        raise TimeoutError("timed out")

    receipt = tt.run_teacher(RESULT, teacher=boom, hebbian_fn=fake_hebbian)
    assert receipt["status"] == "skipped:teacher_unavailable"
    assert receipt["lesson"] is None
    assert receipt["hebbian"]["applied"] is False


def test_exactly_once_by_turn_and_lesson_hash():
    first = tt.run_teacher(RESULT, teacher=fake_teacher_factory(),
                           hebbian_fn=fake_hebbian)
    entries = [{"turn_id": first["turn_id"],
                "lesson_hash": first["lesson_hash"]}]
    second = tt.run_teacher(RESULT, teacher=fake_teacher_factory(),
                            ledger_entries=entries, hebbian_fn=fake_hebbian)
    assert second["status"] == "skipped:duplicate"
    assert second["hebbian"]["applied"] is False


def test_quality_screen_rejects_em_dash_and_rude_and_long():
    bad = {"topic": "who Zeref is", "question": "Who are you?",
           "lesson": "I am Zeref \u2014 Cory made me and I learn every day."}
    assert tt.lesson_quality_ok(bad)[0] is False
    rude = {"topic": "who Zeref is", "question": "Who are you?",
            "lesson": "I am Zeref and you are stupid for asking me that."}
    assert tt.lesson_quality_ok(rude)[0] is False


def test_ledger_append_hash_chain(tmp_path):
    receipt = tt.run_teacher(RESULT, teacher=fake_teacher_factory(),
                             hebbian_fn=fake_hebbian)
    ledger = tmp_path / "ledger.jsonl"
    entry = tt.append_ledger(ledger, receipt)
    assert entry["prev"] == "genesis"
    assert entry["id"] == entry["hash"][:16]
    lines = ledger.read_text().strip().splitlines()
    assert json.loads(lines[0])["turn_id"] == receipt["turn_id"]


def test_corpus_extra_capped_and_validated_only():
    corpus = (ROOT / "scripts" / "zeref_chat_corpus.py").read_text()
    assert '("evidence/zeref-talk-lessons/dialogue.jsonl",0.08,1)' in corpus
    assert "validate_talk_lesson_row" in corpus


def test_workflow_teacher_runs_after_reply_and_never_blocks_talk():
    wf = (ROOT / ".github" / "workflows" / "talk-to-zeref.yml").read_text()
    assert wf.index("- name: Post the reply to the issue") < wf.index(
        "- name: Teacher learns from the completed turn")
    assert "zeref_talk_teacher.py" in wf
    assert "smollm2:360m" in wf
    assert "zeref-talk-lessons" in wf


def test_placeholder_echo_from_proof_run_rejected():
    # Verbatim from proof run 50535286689: teacher echoed the template and
    # review said PASS. Quality screen must reject it regardless.
    lesson = {"topic": "<2 to 5 words>",
              "question": "<one short question Cory might ask again>",
              "lesson": "<what Zeref learns to say, 4 to 25 words, simple "
                        "warm voice, one sentence, no em dash, no links>"}
    ok, reason = tt.lesson_quality_ok(lesson)
    assert ok is False and reason == "placeholder_echo"


def test_example_echo_rejected_and_prompt_has_no_placeholders():
    lesson = {"topic": "the moon at night",
              "question": "Does the moon shine at night?",
              "lesson": "The moon shines at night and I like its soft light."}
    assert tt.lesson_quality_ok(lesson) == (False, "example_echo")
    built = tt.build_teacher_prompt(RESULT)
    assert "<2 to 5 words>" not in built["prompt"]
    assert "never angle brackets" in built["prompt"]


def test_repair_retry_after_echo_reply():
    # Proof run 50537938060: teacher echoed Zeref reply, unparseable.
    calls = []

    def call(prompt):
        calls.append(prompt)
        if prompt.startswith("Review this lesson"):
            return "PASS\nSupported."
        if len(calls) == 1:
            return RESULT["zeref"].strip()  # echo, not a lesson
        return LESSON

    receipt = tt.run_teacher(RESULT, teacher=call, hebbian_fn=fake_hebbian)
    assert receipt["status"] == "admitted"
    assert receipt["teacher_attempts"] == 2


def test_fallback_lesson_from_bare_sentence_proof_run():
    # Proof run 50538995250: teacher wrote the lesson sentence only.
    calls = []

    def call(prompt):
        calls.append(prompt)
        if prompt.startswith("Review this lesson"):
            return "PASS\nSupported."
        return "My name is Zeref, and Cory made me. I learn every day."

    receipt = tt.run_teacher(RESULT, teacher=call, hebbian_fn=fake_hebbian)
    assert receipt["status"] == "admitted"
    assert receipt["lesson"]["topic"] == "who Zeref is"
    assert receipt["lesson"]["question"] == "Who are you, Zeref?"


def test_echo_of_cory_message_rejected_proof_run():
    # Verbatim admitted garbage from proof run 50539558115.
    lesson = {"topic": "who Zeref is", "question": "Who are you, Zeref?",
              "lesson": "Cory said: Hi Zeref, it is Emeth. Who are you, "
                        "and who is Cory? What do you sense right now? "
                        "What is 2 + 2?"}
    ok, reason = tt.lesson_quality_ok(lesson, RESULT["cory"])
    assert ok is False and reason == "question_or_echo"


def test_meta_door_failure_echo_is_not_a_lesson():
    # Proof run 50543158319 verbatim garbage.
    lesson = {"topic": "who Zeref is", "question": "Who are you, Zeref?",
              "lesson": "Door checks failed: ['names_herself', 'knows_cory']"}
    ok, why = tt.lesson_quality_ok(lesson)
    assert not ok and why == "meta_echo"


POISON_TEXT = 'Zeref learned to say "sunflower" and "10" to Cory.'
# Verbatim admitted rows 2026-12-19, lesson hashes 884c6eea1fca (secret
# word topic, after 2 + 2 failure) and 38848d8d8c8a (identical text
# repeated under asking-questions topic). Land PR #1238 closed unmerged.
POISON_ROWS = [
    {"mode": "chat", "source": "zeref-talk-teacher", "label": "TAUGHT",
     "topic": "remembering secret word", "user": "What was the secret word?",
     "assistant": POISON_TEXT,
     "license": "original teacher lesson for Cory Davis",
     "origin": "talk-turn:2dc1757cbe7effea",
     "provenance": {"label": "TEACHER_NOT_BEAST_VOICE",
                    "teacher_model": "smollm2:360m",
                    "teacher_review_passed": True,
                    "turn_id": "2dc1757cbe7effea",
                    "lesson_hash": "884c6eea1fcaad5303f111665e8965b992fc2c11d"
                                   "7557c63b381969aef6680fa",
                    "door_failures": ["recalls_secret_word", "arithmetic"],
                    "pin_step": 50864}},
    {"mode": "chat", "source": "zeref-talk-teacher", "label": "TAUGHT",
     "topic": "asking questions back", "user": "Can you ask me a question?",
     "assistant": POISON_TEXT,
     "license": "original teacher lesson for Cory Davis",
     "origin": "talk-turn:9eb861fce5d0a40a",
     "provenance": {"label": "TEACHER_NOT_BEAST_VOICE",
                    "teacher_model": "smollm2:360m",
                    "teacher_review_passed": True,
                    "turn_id": "9eb861fce5d0a40a",
                    "lesson_hash": "38848d8d8c8a707ddd31cc92c76000ae2587f0a"
                                   "9c90dd606bed8fc1fadb1fd98",
                    "door_failures": ["asks_question_back"],
                    "pin_step": 50864}},
]


def test_poison_rows_884c_and_3884_never_validate():
    for row in POISON_ROWS:
        assert tt.validate_talk_lesson_row(row) is False
    lesson = {"topic": POISON_ROWS[0]["topic"],
              "question": POISON_ROWS[0]["user"], "lesson": POISON_TEXT}
    ok, why = tt.lesson_quality_ok(
        lesson, "Remember the secret word is sunflower. What is 2 + 2?",
        facts={"arithmetic": "2 + 2 = 4"}, zeref_reply="It's 10.")
    assert not ok and why == "third_person_learned_to_say"


def test_wrong_arithmetic_answer_rejected_with_grounded_facts():
    lesson = {"topic": "adding small numbers", "question": "What is 2 + 2?",
              "lesson": "I remember sunflower and two plus two is ten."}
    ok, why = tt.lesson_quality_ok(
        lesson, "What is 2 + 2?", facts={"arithmetic": "2 + 2 = 4"},
        zeref_reply="It's 6.")
    assert not ok and why == "wrong_arithmetic_answer"
    stated = {**lesson, "lesson": "I know that 2 + 2 = 10 now."}
    assert tt.lesson_quality_ok(
        stated, facts={"arithmetic": "2 + 2 = 4"})[1] == \
        "wrong_arithmetic_answer"
    good = {**lesson, "lesson": "Two plus two is four, and I remember it."}
    assert tt.lesson_quality_ok(
        good, "What is 2 + 2?", facts={"arithmetic": "2 + 2 = 4"},
        zeref_reply="It's 10.") == (True, "ok")


def test_lesson_encoding_her_wrong_reply_rejected():
    lesson = {"topic": "adding small numbers", "question": "What is 2 + 2?",
              "lesson": "I say 10 to Cory every single day now."}
    ok, why = tt.lesson_quality_ok(
        lesson, "What is 2 + 2?", facts={"arithmetic": "2 + 2 = 4"},
        zeref_reply="It's 10.")
    assert not ok and why == "encodes_wrong_reply"


def test_duplicate_lesson_text_across_topics_rejected():
    text = "My name is Zeref, and I learn every day with Cory."
    lesson = {"topic": "asking questions back",
              "question": "Can you ask me a question?", "lesson": text}
    ok, why = tt.lesson_quality_ok(lesson, existing_lesson_texts=[text])
    assert not ok and why == "duplicate_lesson_text"
    row = {**POISON_ROWS[1], "assistant": text}
    assert tt.validate_talk_lesson_row(row, [text]) is False
    # A new answer cannot reuse the poisoned answer's review.
    assert tt.validate_talk_lesson_row(row, []) is False
    reviewed = dict(topic=row["topic"], question=row["user"], lesson=text)
    row["provenance"] = dict(row["provenance"], lesson_hash=tt._sha(tt.canonical(reviewed)))
    assert tt.validate_talk_lesson_row(row, []) is True
    assert tt.validate_talk_lesson_row(row, [text]) is False


def test_run_teacher_rejects_poison_and_duplicate_text():
    def poison_teacher(prompt):
        if prompt.startswith("Review this lesson"):
            return "PASS\nSupported."
        return ("TOPIC: remembering secret word\n"
                "QUESTION: What was the secret word?\n"
                "LESSON: " + POISON_TEXT)

    receipt = tt.run_teacher(RESULT, teacher=poison_teacher,
                             hebbian_fn=fake_hebbian)
    # Poison text itself never admits. Grounded repair (2026-12-21)
    # replaces it with a code-grounded first-person lesson, still
    # screen plus exact PASS. That is teachers helping, not loosening.
    assert receipt["status"] == "admitted"
    assert receipt["lesson_source"] == "grounded_teacher_repair"
    assert POISON_TEXT not in receipt["lesson"]["lesson"]
    assert "learned to say" not in receipt["lesson"]["lesson"]
    # Same lesson text already admitted under another topic: duplicate.
    first = tt.run_teacher(RESULT, teacher=fake_teacher_factory(),
                           hebbian_fn=fake_hebbian)
    assert first["status"] == "admitted"
    assert first["row"]["provenance"]["grounded_facts"]["arithmetic"] == \
        "2 + 2 = 4"
    second = tt.run_teacher(
        RESULT, teacher=fake_teacher_factory(), hebbian_fn=fake_hebbian,
        recent_lessons=[first["lesson"]["lesson"]])
    assert second["status"] == "rejected:quality"
    assert second["gate_verdict"] == "duplicate_lesson_text"
    entries = [{"turn_id": "other", "lesson_hash": "other",
                "lesson_text_hash": first["lesson_text_hash"]}]
    third = tt.run_teacher(RESULT, teacher=fake_teacher_factory(),
                           ledger_entries=entries, hebbian_fn=fake_hebbian)
    assert third["status"] == "skipped:duplicate"


def test_teacher_prompt_has_plain_goals_not_check_names():
    # Talk runs 50564097713 and 50564379319: SmolLM2 copied the literal
    # failed-check list as its lesson, rejected meta_echo both attempts.
    built = tt.build_teacher_prompt(
        {"cory": "Who are you, Zeref? Who is Cory?",
         "zeref": " The answer is the answer.", "step": 50864,
         "checkpoint_sha256": "x", "senses_detail": {}, "window": {}})
    assert built["door_failures"]
    assert "names_herself" not in built["prompt"]
    assert "knows_cory" not in built["prompt"]
    assert "Door checks failed" not in built["prompt"]
    assert "say her own name, Zeref" in built["prompt"]


def test_instruction_echo_lesson_rejected():
    # Branch proof 50565246173 admitted this verbatim lesson shape.
    ok, reason = tt.lesson_quality_ok(
        {"topic": "who Zeref is", "question": "Who are you, Zeref?",
         "lesson": "Zeref is my name, and Cory made me and she is my "
                   "person. Never mention checks or lists."})
    assert not ok and reason == "meta_echo"


def test_third_person_role_garbled_lesson_rejected():
    lesson = {"topic": "learning from talk",
              "question": "What did you learn?",
              "lesson": "Zeref, Cory's person, is her teacher and "
                        "friend. She likes the soft light."}
    ok, reason = tt.lesson_quality_ok(
        lesson, "Hello Zeref, who are you?",
        zeref_reply=" I'm Zeref. Rawr.")
    assert ok is False
    assert reason == "third_person_self_reference"


def test_thread_secret_word_reaches_teacher_facts():
    result = dict(RESULT)
    result["cory"] = "What was the secret word I told you?"
    result["zeref"] = " I'm not sure."
    built = tt.build_teacher_prompt(
        result, thread="Cory: Remember, the secret word is sunflower.")
    assert built["facts"]["secret_word"] == "sunflower"
    assert built["door_failures"] == ["recalls_secret_word"]


def _recorded_result(cory):
    import hashlib as _hl
    import struct as _st
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "scripts"))
    from zeref_recorded_talk_condition import capture as _capture
    vector = [0.0] * 62
    vector[12] = 0.25
    mask = [False] * 62
    mask[0] = mask[12] = True
    digest = _hl.sha256(_st.pack("<62f", *vector)).hexdigest()
    receipt = {"cond62": {
        "schema": "beastbox-cond62/v1", "scope": "owner", "width": 62,
        "present_mask": mask, "vector_sha256": digest,
        "slots_12_17_semantics": "her54_body_derived",
        "slots_12_17_semantics_contract": "beastbox-cond62-slots12-17/v1",
        "blocks": {
            "dyn12": {"source": "owner:onyxx_cns_dyn12"},
            "her54_body": {
                "source": "owner:onyxx_her54_output_condition54_12_17",
                "semantics": "her54_body_derived"}}}}
    result = {**RESULT, "cory": cory, "condition54": receipt,
              "release_asset_verified": True}
    decision = {"vector": vector, "present": True, "width_sent": 62}
    senses = {"labels": ["DERIVED"], "tick": 7}
    result["recorded_condition"] = _capture(
        decision, receipt, senses, cory, result["checkpoint_sha256"],
        "chat")
    assert result["recorded_condition"]["present"]
    return result


def test_recorded_exact_question_preserved_before_review():
    exact = "Hey Zeref, tell me who you are please?"
    receipt = tt.run_teacher(_recorded_result(exact),
                             teacher=fake_teacher_factory(),
                             hebbian_fn=fake_hebbian)
    assert receipt["status"] == "admitted", receipt
    assert receipt["question_source"] == "exact_cory_recorded"
    assert receipt["recorded_question_preserved"] is True
    assert receipt["teacher_question_sha256"]
    assert receipt["row"]["user"] == exact
    assert receipt["recorded_condition"]["present"] is True
    assert receipt["row"]["recorded_cond62"][12] == 0.25
    proof = receipt["row"]["provenance"]["recorded_cond_proof"]
    assert proof["slots_12_17_semantics"] == "her54_body_derived"
    assert tt.validate_talk_lesson_row(receipt["row"])


def test_recorded_exact_question_quality_and_heldout_reject_whole():
    long_exact = "Who are you " + "please tell me kindly " * 12 + "?"
    receipt = tt.run_teacher(_recorded_result(long_exact),
                             teacher=fake_teacher_factory(),
                             hebbian_fn=fake_hebbian)
    assert receipt["status"] == "rejected:quality"
    assert receipt["recorded_question_preserved"] is True
    assert "row" not in receipt
    assert receipt["hebbian"]["applied"] is False
    import hashlib as _hl
    original = tt.heldout_prompt_hashes
    tt.heldout_prompt_hashes = lambda path=None: {
        _hl.sha256(b"who are you").hexdigest()}
    try:
        receipt = tt.run_teacher(_recorded_result("Who are you?"),
                                 teacher=fake_teacher_factory(),
                                 hebbian_fn=fake_hebbian)
    finally:
        tt.heldout_prompt_hashes = original
    assert receipt["status"] == "rejected:heldout_exact_question"
    assert receipt["recorded_question_preserved"] is True
    assert "row" not in receipt


def test_partial_identity_and_paraphrases_reach_teacher_goals():
    failures = tt.door_failures("Say your name. Who are Emeth and Cory?", "I am Zeref.", {})
    assert failures == ["knows_cory", "knows_emeth"]
    assert not tt.door_failures("Who are Cory and Emeth?",
                                "Cory made me and Emeth is my teacher.", {})
    assert tt.door_failures("What can you hear now?", "I remember.", {}) == ["answers_senses"]
    assert not tt.door_failures("What can you see?", "I cannot see you.", {})
    assert tt.door_failures("What do you want to ask me?", "Hello.", {}) == ["asks_question_back"]


def test_review_does_not_follow_an_edited_target_or_wrong_turn():
    receipt = tt.run_teacher(RESULT, teacher=fake_teacher_factory(), hebbian_fn=fake_hebbian)
    row = receipt["row"]
    assert tt.validate_talk_lesson_row(row)
    for patch in ({"assistant": "The tree has a woody trunk."}, {"user": "What is a tree?"},
                  {"topic": "woody trees"}, {"origin": "talk-turn:another"},
                  {"provenance": dict(row["provenance"], lesson_text_hash="a"*64)}):
        assert not tt.validate_talk_lesson_row({**row, **patch})


def test_canonical_heldout_never_spends_review_or_hebbian(monkeypatch):
    import hashlib
    teacher = fake_teacher_factory()
    block = hashlib.sha256(b"who are you zeref").hexdigest()
    monkeypatch.setattr(tt, "heldout_prompt_hashes", lambda: {block})
    receipt = tt.run_teacher(RESULT, teacher=teacher)
    assert receipt["status"] == "rejected:heldout_lesson"
    assert len(teacher.calls) == 1
    assert "row" not in receipt and not receipt["hebbian"]["applied"]


def test_grounded_repairs_are_separate_training_material():
    held = tt.heldout_prompt_hashes()
    for key in ("names_herself", "knows_cory", "knows_emeth", "answers_senses",
                "asks_question_back", "says_what_she_is"):
        candidate = tt.grounded_lesson({}, {}, [key])
        assert tt.lesson_quality_ok(candidate)[0]
        assert not tt.prompt_is_heldout(candidate["question"], held)
