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
    assert '("evidence/zeref-talk-lessons/dialogue.jsonl",0.02,3)' in corpus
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
