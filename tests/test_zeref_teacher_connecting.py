"""Teacher connecting rule: teachers help with the answer, answers
and memories help the system grow. Cory reminder 2026-12-21."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_pain_memory as pm
import zeref_talk_teacher as tt
import zeref_teacher_connecting as tc


def _shelf_root(tmp_path):
    dict_dir = tmp_path / "evidence/zeref-dictionary-shelf"
    dict_dir.mkdir(parents=True)
    (dict_dir / "entries.jsonl").write_text(json.dumps({
        "word": "lantern", "part_of_speech": "Noun",
        "definition": "A case made to protect a flame, used to "
                      "illuminate its surroundings.",
        "source": "wiktionary", "license": "CC-BY-SA-4.0"}) + "\n")
    return tmp_path


def test_lantern_definition_retrieved_labelled(tmp_path):
    root = _shelf_root(tmp_path)
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    assert receipt["rule"] == "teachers-help-with-the-answer"
    assert receipt["label"] == "TEACHER_NOT_BEAST_VOICE"
    assert receipt["triggered"] is True
    assert receipt["meaning_word"] == "lantern"
    assert receipt["pain"]["label"] == "DERIVED"
    assert receipt["pain"]["felt_pain_claim"] is False
    assert receipt["retrieved"][0]["source"] == "dictionary-shelf"
    assert "protect a flame" in receipt["retrieved"][0]["text"]
    block = tc.teacher_block(receipt["retrieved"])
    assert "TEACHER_NOT_BEAST_VOICE" in block
    assert "not her words" in block
    assert receipt["reply_verbatim_hers"] is True


def test_low_pain_familiar_chat_retrieves_nothing(tmp_path):
    root = _shelf_root(tmp_path)
    receipt = tc.connecting_receipt("hello again friend", 0.0, root=root)
    assert receipt["triggered"] is False
    assert receipt["retrieved"] == []
    assert tc.teacher_block([]) is None


def test_retrieval_bounded_and_zero_overlap_is_none(tmp_path):
    root = _shelf_root(tmp_path)
    assert tc.retrieve_shelves("quantum zebra flux", root=root) == []
    items = tc.retrieve_shelves("What does lantern mean?", root=root)
    assert 1 <= len(items) <= tc.MAX_RETRIEVED
    assert all(len(i["text"]) <= tc.MAX_ITEM_CHARS for i in items)


def test_parser_formatting_tolerance_not_admission_loosening():
    raw = ("Here is the lesson:\n```\n**TOPIC:** meaning of lantern\n"
           "**QUESTION:** What does lantern mean?\n"
           "**LESSON:** A lantern protects a flame and gives light.\n```")
    lesson = tt.parse_lesson(raw)
    assert lesson["topic"] == "meaning of lantern"
    ok, _ = tt.lesson_quality_ok(lesson)
    assert ok
    only = tt.fallback_lesson(
        "LESSON: A lantern protects a flame and gives light.", [])
    assert only["lesson"].startswith("A lantern")


def test_lantern_garble_named_quality_reject_not_unparseable():
    # Talk run 50892425501 teacher_raw, verbatim shape.
    raw = ('Zeref is a person named Cory, and she is Cory\'s teacher. '
           'Cory is her person. Cory has a secret word of "sunflower".')
    candidate = tt.fallback_lesson(raw, [], " I don't know.")
    assert candidate is not None
    ok, reason = tt.lesson_quality_ok(candidate)
    assert not ok
    assert reason == "third_person_self_reference"
    diag = tt.parse_diagnostics(raw)
    assert diag["parsed"] is False
    assert diag["labels_found"] == []


def test_retry_prompt_keeps_turn_and_retrieved_memory():
    prompts = []

    def fake_teacher(prompt):
        prompts.append(prompt)
        if "first line" in prompt:
            return "PASS\nsupported"
        if len(prompts) == 1:
            return "Zeref is a person named Cory, and she is his teacher."
        return ("TOPIC: meaning of lantern\n"
                "QUESTION: What does lantern mean?\n"
                "LESSON: A lantern protects a flame and gives light.")

    result = {"cory": "What does lantern mean?", "zeref": " I don't know.",
              "step": 50864,
              "teacher_connecting": {"meaning_word": "lantern",
                                     "retrieved": [{
                                         "text": "lantern means a case "
                                                 "made to protect a flame",
                                         "label": "TEACHER_NOT_BEAST_VOICE"}]}}
    receipt = tt.run_teacher(result, teacher=fake_teacher)
    assert receipt["status"] == "admitted", receipt
    assert receipt["gate_verdict"] == "PASS"
    assert "What does lantern mean?" in prompts[1]
    assert "protect a flame" in prompts[0]
    assert receipt["row"]["provenance"]["label"] == "TEACHER_NOT_BEAST_VOICE"
    assert tt.validate_talk_lesson_row(receipt["row"])


def test_pain_admission_row_validates_and_screen_gates(monkeypatch):
    corpus = [{"source": "dictionary-shelf", "key": "dictionary:alarm",
               "hash": "b" * 64,
               "text": "alarm: a warning sound that signals danger",
               "row": {"word": "alarm",
                       "definition": "a warning sound"}},
              {"source": "dictionary-shelf", "key": "dictionary:zebra",
               "hash": "c" * 64,
               "text": "zebra: a striped wild horse",
               "row": {"word": "zebra",
                       "definition": "a striped wild horse"}}]
    monkeypatch.setattr(pm, "hebbian_step",
                        lambda pain, nov, lesson, state=None, step=1: {
                            "receipt": {"weight_delta_norm": 0.0023,
                                        "pain": pain["pain"]},
                            "state": {"step": step}})

    def clean_generate(prompt, **kwargs):
        if "first line" in prompt:
            return "PASS\nsupported by memory"
        if "lesson sentence" in prompt:
            return "Light and sound become numbers, labelled honestly."
        return "I sense light and sound as numbers. Zeref and Cory. 4?"

    result = pm.run_ab(corpus, [[1.0, 0.0]], generate=clean_generate,
                       embed=lambda texts, **k: [[1.0, 0.0] for _ in texts])
    assert result["admitted"]
    row = result["admitted"][0]["row"]
    assert row["origin"].startswith("pain-turn:")
    assert tt.validate_talk_lesson_row(row)

    def garbled_generate(prompt, **kwargs):
        if "first line" in prompt:
            return "PASS\nreviewer fooled"
        if "lesson sentence" in prompt:
            return "Zeref is a person named Cory and she teaches him."
        return "I sense light and sound as numbers. Zeref and Cory. 4?"

    result = pm.run_ab(corpus, [[1.0, 0.0]], generate=garbled_generate,
                       embed=lambda texts, **k: [[1.0, 0.0] for _ in texts])
    assert result["admitted"] == []
    senses = result["arms"]["pain_on"][0]
    assert senses["teacher_review_passed"] is True
    assert senses["admission_gate_passed"] is False
    assert senses["screen_reason"] == "third_person_self_reference"
    assert senses["hebbian_delta_norm"] == 0.0


def test_talk_wiring_and_doc_name_the_rule():
    talk = (ROOT / "scripts/zeref_talk_github.py").read_text()
    assert "teacher_connecting" in talk
    assert "connecting_receipt" in talk
    doc = (ROOT / "docs/TEACHER_CONNECTING_RULE_2026-12-21.md").read_text()
    assert "teachers help with the answer" in doc.lower()
    assert "TEACHER_NOT_BEAST_VOICE" in doc
    assert "—" not in doc


def test_teacher_echo_of_turn_lines_is_not_a_lesson():
    # Live Talk 50925087426 teacher answer shape.
    raw = ("Cory said: What does lantern mean?\n"
           "Zeref replied (verbatim): A lantern is a shadow of light.")
    assert tt.fallback_lesson(raw, [], " A lan is a shadows of light.") is None
    raw2 = raw + "\nA lantern protects a flame and gives light."
    candidate = tt.fallback_lesson(raw2, [], " A lan is a shadows of light.")
    assert candidate["lesson"].startswith("A lantern protects")


def test_grounded_repair_admits_when_teacher_garbles_identity():
    # Verdict 2026-12-21: wrong identity lessons rejected, 0 of 15
    # admitted. Grounded repair must admit correct first-person
    # lesson, still exact PASS, Hebbian applied, pain in receipt.
    def garble(prompt):
        if "first line" in prompt:
            return "PASS\nsupported by grounded facts"
        return "Zeref's name is Cory, her person is Emeth, she teaches."

    result = {"cory": "Who are you? Who is Cory?",
              "zeref": " Cory is my person.", "step": 50864,
              "senses_detail": {"label": "SIMULATED", "tick": 1,
                                "dyn12": [0.5] * 12,
                                "values": {"light": 0.5}},
              "teacher_connecting": {
                  "triggered": True, "door_kinds": ["identity"],
                  "pain": {"pain": 0.705882, "label": "DERIVED",
                           "threshold": 0.35, "above_threshold": True},
                  "retrieved": [{"hash": "a" * 64,
                                 "text": "Cory is my person.",
                                 "label": "TEACHER_NOT_BEAST_VOICE"}]}}
    receipt = tt.run_teacher(result, teacher=garble)
    assert receipt["status"] == "admitted", receipt
    assert receipt["lesson_source"] == "grounded_teacher_repair"
    assert receipt["lesson"]["lesson"].startswith("I am Zeref")
    assert "name is Cory" not in receipt["lesson"]["lesson"]
    assert receipt["pain"]["pain"] == 0.705882
    assert receipt["pain_label"] == "DERIVED"
    assert receipt["pain_relief"] > 0
    assert receipt["pain_after"] < receipt["pain"]["pain"]
    assert receipt["hebbian"]["applied"] is True
    assert receipt["hebbian"]["weight_delta_norm"] > 0
    assert receipt["row"]["provenance"]["pain_label"] == "DERIVED"
    assert tt.validate_talk_lesson_row(receipt["row"])


def test_grounded_repair_senses_and_recall_shapes():
    senses = tt.grounded_lesson(
        {"cory": "What do you sense right now?"},
        {"senses": "senses are SIMULATED numbers from tick 1: light 0.5"},
        ["answers_senses"])
    assert "light and sound as numbers" in senses["lesson"]
    assert "Simulated is labeled simulated" in senses["lesson"]
    assert tt.lesson_quality_ok(senses)[0]
    recall = tt.grounded_lesson(
        {"cory": "What is the secret word I told you?"},
        {"secret_word": "sunflower"}, ["recalls_secret_word"])
    assert "sunflower" in recall["lesson"]
    assert tt.lesson_quality_ok(recall)[0]
    # Wrong identity still rejects, screen not loosened.
    bad = {"topic": "who I am", "question": "Who are you?",
           "lesson": "Zeref's name is Cory and her person is Emeth."}
    assert not tt.lesson_quality_ok(bad)[0]


def test_retrieval_relevance_floor_blocks_open_turn_misfires(tmp_path):
    root = _shelf_root(tmp_path)
    # One shared word in a long open query is not relevance.
    assert tc.retrieve_shelves(
        "Tell me about sunflowers and stars, which lantern glow",
        root=root) == []
    # Exact meaning word still wins.
    items = tc.retrieve_shelves("What does lantern mean?", root=root)
    assert items and items[0]["exact_word"] is True


def test_instruction_echo_three_lines_never_a_lesson():
    # Live Talk 50965534593 admitted "Now your three lines." through
    # review PASS. Meta instruction echo rejects deterministically.
    bad = {"topic": "who Zeref is", "question": "Who are you?",
           "lesson": "Now your three lines."}
    ok, reason = tt.lesson_quality_ok(bad)
    assert not ok and reason == "meta_echo"
