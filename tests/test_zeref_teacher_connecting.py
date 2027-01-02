"""Teacher connecting rule: teachers help with the answer, answers
and memories help the system grow. Cory reminder 2026-12-21."""
import json
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_pain_memory as pm
import zeref_talk_teacher as tt
import zeref_teacher_connecting as tc


def _oracle_doc(hashes):
    return {"format": "zeref-self-study-heldout-hashes-v1",
            "oracle_unique_normalized": len(hashes),
            "oracle_sha256": "e" * 64, "hashes": hashes}


def _h16(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _gate_doc(prompts=(), answers=()):
    """Synthetic hashed gate screen in the build_heldout_screen shape.

    Test prompts are invented here, hashed the same way the builder
    hashes gate items, and never written as heldout text anywhere.
    """
    rows = []
    for prompt in prompts:
        words = prompt.lower().split()
        rows.append({
            "p": _h16(" ".join(words)),
            "a": None,
            "pb": sorted({_h16(words[i] + " " + words[i + 1])
                          for i in range(len(words) - 1)}),
        })
    for answer in answers:
        rows.append({"p": _h16("unrelated gate prompt " + answer),
                     "a": _h16(answer.lower()),
                     "pb": [_h16("unrelated gate"), _h16("gate prompt")]})
    if not rows:
        rows = [{"p": "0" * 16, "a": None, "pb": ["1" * 16, "2" * 16]}]
    return {"schema": "zeref-heldout-screen/v1", "items": len(rows),
            "sources": ["synthetic-test-gate"], "rows": rows}


def _write_gate(root, doc):
    gate_dir = root / "apps/beastbox-cloud/lib/zeref"
    gate_dir.mkdir(parents=True, exist_ok=True)
    (gate_dir / "heldout-screen.json").write_text(json.dumps(doc))


def _shelf_root(tmp_path):
    dict_dir = tmp_path / "evidence/zeref-dictionary-shelf"
    dict_dir.mkdir(parents=True)
    screen_dir = tmp_path / "evidence/zeref-self-study"
    screen_dir.mkdir(parents=True)
    (screen_dir / "heldout-hashes.json").write_text(json.dumps(_oracle_doc(["f" * 64])))
    _write_gate(tmp_path, _gate_doc())
    (dict_dir / "entries.jsonl").write_text(json.dumps({
        "word": "lantern", "part_of_speech": "Noun",
        "definition": "A case made to protect a flame, used to "
                      "illuminate its surroundings.",
        "source": "wiktionary", "license": "CC-BY-SA-4.0",
        "source_url": "https://en.wiktionary.org/wiki/lantern"}) + "\n")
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


def test_dictionary_receipt_preserves_source_and_rejects_invalid_row(tmp_path):
    root = _shelf_root(tmp_path)
    shelf = root / "evidence/zeref-dictionary-shelf/entries.jsonl"
    good = json.loads(shelf.read_text())
    bad = dict(good, definition="Poison row with false source", source_url="none")
    good_line = json.dumps(good)
    shelf.write_text(json.dumps(bad) + "\n" + good_line + "\n")
    item = tc.retrieve_shelves("What does lantern mean?", root=root)[0]
    assert item["source_url"] == good["source_url"]
    assert item["license"] == "CC-BY-SA-4.0"
    assert item["source_row_sha256"] == hashlib.sha256(good_line.encode()).hexdigest()
    assert item["source_ref"].endswith("#L2")
    assert item["excerpt_sha256"] == hashlib.sha256(item["text"].encode()).hexdigest()
    assert item["lookup_only"] is True


def test_heldout_prompt_never_reaches_scaffold_and_missing_screen_fails_closed(tmp_path):
    root = _shelf_root(tmp_path)
    screen = root / "evidence/zeref-self-study/heldout-hashes.json"
    held = hashlib.sha256(b"what does lantern mean").hexdigest()
    screen.write_text(json.dumps(_oracle_doc([held])))
    assert tc.retrieve_shelves("What does lantern mean?", root=root) == []
    # Alternate phrasing still cannot retrieve the held-out source row.
    assert tc.retrieve_shelves("define lantern", root=root) == []
    screen.unlink()
    assert tc.retrieve_shelves("What does lantern mean?", root=root) == []


def test_streaming_retrieval_does_not_materialize_whole_dictionary(tmp_path, monkeypatch):
    root = _shelf_root(tmp_path)
    shelf = root / "evidence/zeref-dictionary-shelf/entries.jsonl"
    good = json.loads(shelf.read_text())
    with shelf.open("w") as stream:
        # Many overlapping rows, and an invalid oversized line. The valid
        # row remains retrievable without materializing the entire file.
        stream.write('{"oversized":"' + "x" * (2 * tc.MAX_SHELF_ROW_BYTES) + '"}\n')
        for i in range(38757):
            word = "lantern" + "".join(chr(97 + (i // (26 ** j)) % 26)
                                       for j in range(4))
            row = dict(good, word=word, source_url="https://en.wiktionary.org/wiki/" + word)
            stream.write(json.dumps(row) + "\n")
        stream.write(json.dumps(good) + "\n")
    original = Path.read_text
    def prohibit_bulk_read(path, *args, **kwargs):
        if path == shelf:
            raise AssertionError("dictionary lookup must stream")
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, "read_text", prohibit_bulk_read)
    items = tc.retrieve_shelves("What does lantern mean?", root=root)
    assert len(items) <= tc.MAX_RETRIEVED
    assert items[0]["exact_word"] is True
    assert items[0]["source_ref"].endswith("#L38759")


def test_licensed_world_and_subjects_reach_teacher_scaffold_with_source(tmp_path):
    root = _shelf_root(tmp_path)
    world_dir = root / "evidence/zeref-world-001"
    world_dir.mkdir(parents=True)
    row = {"assistant": "Aristotle was a Greek philosopher.",
           "author": "Simple English Wikipedia contributors",
           "license": "CC BY-SA 4.0",
           "license_url": "https://creativecommons.org/licenses/by-sa/4.0/",
           "revision_id": 10803673,
           "source": "https://simple.wikipedia.org/w/index.php?title=Aristotle&oldid=10803673",
           "split": "bank", "subject": "world_knowledge",
           "title": "Aristotle", "user": "Who was Aristotle?"}
    bad = dict(row, split="heldout", assistant="held-out answer")
    (world_dir / "qa.jsonl").write_text(json.dumps(bad) + "\n" + json.dumps(row) + "\n")
    # The separate heldout file is never read.
    (world_dir / "heldout.jsonl").write_text(json.dumps(bad))
    items = tc.retrieve_shelves("Who was Aristotle?", root=root)
    item = next(i for i in items if i["source"] == "world-001")
    assert item["text"] == row["assistant"]
    assert item["license"] == row["license"]
    assert item["source_url"] == row["source"]
    assert item["revision_id"] == row["revision_id"]
    assert "held-out answer" not in tc.teacher_block(items)
    assert "TEACHER_NOT_BEAST_VOICE" in tc.teacher_block(items)

    subject_dir = root / "evidence/zeref-knowledge-003"
    subject_dir.mkdir(parents=True)
    subject = {"assistant": "A complete sentence expresses a full thought.",
               "author": "Grok Bot for Cory Davis, original",
               "bank_id": "english-001", "license": "same as repository",
               "source": "zeref-knowledge-003", "topic": "english",
               "user": "What should I know about a sentence?"}
    (subject_dir / "dialogue.jsonl").write_text(json.dumps(subject) + "\n")
    result = tc.connecting_receipt(subject["user"], 1.0, root=root)
    selected = next(i for i in result["retrieved"] if i["source"] == "knowledge-003")
    assert selected["text"] == subject["assistant"]
    assert selected["author"] == subject["author"]
    assert selected["license"] == "same as repository"
    assert result["teacher_block_present"] is True


def test_training_dictionary_slice_validates_before_dedupe(tmp_path, monkeypatch):
    # This slice does not execute model inference. Load its real source
    # without importing the heavyweight model evaluation engine in this CI.
    import importlib.util
    import types
    eval_stub = types.ModuleType("rawrphos_chat_eval")
    eval_stub.PAIRS, eval_stub.CHAT = [], []
    char_stub = types.ModuleType("zeref_character_check")
    char_stub.CHARACTER_PROMPTS = []
    monkeypatch.setitem(sys.modules, "rawrphos_chat_eval", eval_stub)
    monkeypatch.setitem(sys.modules, "zeref_character_check", char_stub)
    spec = importlib.util.spec_from_file_location(
        "dictionary_slice_contract", ROOT / "scripts/zeref_chat_corpus.py")
    corpus = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(corpus)
    root = _shelf_root(tmp_path)
    shelf = root / "evidence/zeref-dictionary-shelf/entries.jsonl"
    good = json.loads(shelf.read_text())
    bad = dict(good, definition="Untrusted source row before valid row",
               license="not approved")
    other = dict(good, word="bogus", source_url="not a source")
    shelf.write_text("\n".join(map(json.dumps, [bad, other, good])) + "\n")
    monkeypatch.setattr(corpus, "DICTIONARY", shelf)
    rows = corpus.dictionary_slice(100, set())
    assert len(rows) == 1
    assert rows[0]["user"] == "What does lantern mean?"
    assert good["definition"] in rows[0]["assistant"]
    assert rows[0]["license"] == good["license"]
    assert rows[0]["origin"] == good["source_url"]


def test_common_question_words_do_not_pull_unrelated_authored_answers(tmp_path):
    root = _shelf_root(tmp_path)
    d = root / "evidence/zeref-lessons-006"
    d.mkdir(parents=True)
    common = {"source": "zeref-lessons-006", "split": "train",
              "teacher_role": "AUTHORED_BY_EMETH_FOR_CORY",
              "author": "original authored text"}
    rows = [dict(common, user="Who was the father?",
                 assistant="He was kind to people.", topic="family"),
            dict(common, user="Like a lantern, how does an anglerfish lure prey?",
                 assistant="The anglerfish catches fish with light.", topic="fish")]
    (d / "dialogue.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n")
    assert tc.retrieve_shelves("Who was Aristotle?", root=root) == []
    assert all(i["source"] == "dictionary-shelf" for i in
               tc.retrieve_shelves("What does lantern mean?", root=root))


def test_exact_arithmetic_lookup_does_not_mix_another_number_problem(tmp_path):
    root = _shelf_root(tmp_path)
    d = root / "evidence/zeref-lessons-006"
    d.mkdir(parents=True)
    common = {"source": "zeref-lessons-006", "split": "train",
              "teacher_role": "AUTHORED_BY_EMETH_FOR_CORY",
              "author": "original authored text"}
    rows = [dict(common, user="Math lesson. What is 4 plus 3?",
                 assistant="4 plus 3 equals 7.", topic="math-add-4-3"),
            dict(common, user="Math lesson. What is 6 plus 7?",
                 assistant="6 plus 7 equals 13.", topic="math-add-6-7")]
    (d / "dialogue.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n")
    items = tc.retrieve_shelves(rows[0]["user"], root=root)
    assert [item["text"] for item in items] == [rows[0]["assistant"]]


def test_final_mix_oracle_and_gate_screen_all_original_user_turns(tmp_path):
    import pytest
    from zeref_educational_screen import load_oracle, prompt_hash, screen_mix_rows, verify_mix_rows
    screen_path = tmp_path / "oracle.json"
    collision = prompt_hash("A forbidden question?")
    screen_path.write_text(json.dumps(_oracle_doc([collision])))
    oracle = load_oracle(screen_path)
    clean = {"source": "clean", "user": "A new lesson?", "assistant": "A new answer."}
    forbidden_turn = {"source": "prior", "user": "A new lesson?",
                      "assistant": "Answer.",
                      "messages": [{"role": "user", "content": "A FORBIDDEN question!"}]}
    forbidden_history = {"source": "history", "user": "Another new lesson?",
                         "assistant": "Answer.", "talk_inputs":
                         {"history": [{"user": "A forbidden question?", "assistant": "old"}]}}
    gate = {"source": "gate", "user": "Gate question?", "assistant": "Answer."}
    rows = [clean, forbidden_turn, forbidden_history, gate]
    kept, receipt = screen_mix_rows(rows, oracle=oracle, gate_prompts=["gate question"])
    assert kept == [clean]
    assert receipt["excluded_rows"] == 3
    assert receipt["oracle_collision_rows"] == 2
    assert receipt["gate_collision_rows"] == 1
    assert receipt["excluded_by_source"] == {"gate": 1, "history": 1, "prior": 1}
    _none, url_receipt = screen_mix_rows([dict(forbidden_turn, source="https://example.test/private-title", split="bank")], oracle=oracle, gate_prompts=["gate question"])
    assert url_receipt["excluded_by_source"] == {"zeref-world-001": 1}
    assert "private-title" not in json.dumps(url_receipt)
    assert receipt["heldout_collisions_after"] == receipt["gate_collisions_after"] == 0
    with pytest.raises(ValueError, match="actual educational mix contains"):
        verify_mix_rows(rows, oracle=oracle, gate_prompts=["gate question"])
    with pytest.raises(ValueError, match="gate hash screen is empty"):
        verify_mix_rows(kept, oracle=oracle, gate_prompts=[])
    verified = verify_mix_rows(kept, oracle=oracle, gate_prompts=["gate question"])
    assert verified["excluded_rows"] == 0
    assert verified["oracle_file_sha256"] == receipt["oracle_file_sha256"]
    screen_path.write_text(json.dumps(dict(_oracle_doc([collision]), oracle_unique_normalized=2)))
    with pytest.raises(ValueError, match="oracle hash list"):
        load_oracle(screen_path)


def test_existing_knowledge_oracle_overlap_is_screened_without_deleting_source(monkeypatch):
    import importlib.util
    import types
    eval_stub = types.ModuleType("rawrphos_chat_eval")
    eval_stub.PAIRS, eval_stub.CHAT = [], []
    char_stub = types.ModuleType("zeref_character_check")
    char_stub.CHARACTER_PROMPTS = []
    monkeypatch.setitem(sys.modules, "rawrphos_chat_eval", eval_stub)
    monkeypatch.setitem(sys.modules, "zeref_character_check", char_stub)
    spec = importlib.util.spec_from_file_location(
        "knowledge_screen_contract", ROOT / "scripts/zeref_chat_corpus.py")
    corpus = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(corpus)
    monkeypatch.chdir(ROOT)
    path = "evidence/zeref-knowledge-003/dialogue.jsonl"
    before = (ROOT / path).read_bytes()
    assert corpus.extra_slice(path, 0.05, 2, 2788, {"synthetic unrelated gate prompt"}) == []
    receipt = corpus.EDUCATIONAL_SCREEN_BY_SOURCE[path]
    assert receipt["input_rows"] == receipt["excluded_rows"] == 31
    assert receipt["oracle_collision_rows"] == 31
    assert receipt["kept_rows"] == 0
    assert (ROOT / path).read_bytes() == before


def test_cli_single_prepare_writer_records_hash_chain_and_byte_stable_second_pass(tmp_path, monkeypatch):
    import zeref_educational_screen as screen
    oracle_path = tmp_path / "oracle.json"
    oracle_path.write_text(json.dumps(_oracle_doc([screen.prompt_hash("Unsafe old query?")])))
    oracle = screen.load_oracle(oracle_path)
    monkeypatch.setattr(screen, "load_oracle", lambda: oracle)
    monkeypatch.setattr(screen, "_gate_hashes", lambda gate_prompts=None: frozenset({screen.prompt_hash("synthetic gate question")}))
    mix = tmp_path / "chat-mix.jsonl"
    clean = {"source": "clean", "user": "Valid question?", "assistant": "Valid answer."}
    old = {"source": "old", "user": "Unsafe old query?", "assistant": "Old answer."}
    original = ("\n".join(map(json.dumps, [old, clean])) + "\n").encode()
    mix.write_bytes(original)
    manifest = mix.with_suffix(".manifest.json")
    manifest.write_text(json.dumps({"rows": 2, "jsonl_sha256": hashlib.sha256(original).hexdigest(),
                                    "extra_sources": {"rows_by_source": {"old": 1, "clean": 1}}}))
    pre = tmp_path / "chat-mix.prejoin-heldout-screen.json"
    final = tmp_path / "chat-mix.heldout-screen.json"
    assert screen.main(["--screen-final-mix", str(mix), "--receipt", str(pre)]) == 0
    pre_receipt = json.loads(pre.read_text())
    assert pre_receipt["excluded_rows"] == 1
    assert pre_receipt["input_mix_sha256"] == hashlib.sha256(original).hexdigest()
    assert [json.loads(line) for line in mix.read_bytes().splitlines()] == [clean]
    first_clean = mix.read_bytes()
    assert screen.main(["--screen-final-mix", str(mix), "--receipt", str(final)]) == 0
    assert mix.read_bytes() == first_clean
    final_receipt = json.loads(final.read_text())
    assert final_receipt["excluded_rows"] == 0
    assert final_receipt["input_mix_sha256"] == final_receipt["output_mix_sha256"]
    assert final_receipt["output_mix_sha256"] == pre_receipt["output_mix_sha256"]
    m = json.loads(manifest.read_text())
    assert m["rows"] == 1
    assert m["jsonl_sha256"] == final_receipt["output_mix_sha256"]
    assert m["extra_sources"]["rows_by_source"] == {"old": 1, "clean": 1}
    assert len(m["educational_final_screen_history"]) == 2
    assert m["educational_final_screen_history"][-1]["receipt_sha256"] == hashlib.sha256(final.read_bytes()).hexdigest()


def test_prepare_workflow_screens_after_legacy_appenders_and_packs_final_receipt():
    workflow = (ROOT / ".github/workflows/zeref-continuous-learning-006.yml").read_text()
    legacy = workflow.index("python scripts/zeref_self_learn_join.py")
    pre = workflow.index("--receipt build/zeref-006/chat-mix.prejoin-heldout-screen.json")
    pack = workflow.index("Pack the shared round inputs")
    final = workflow.index("--receipt build/zeref-006/chat-mix.heldout-screen.json")
    join = workflow.index("Join immutable screened self-study")
    assert legacy < pre < join < pack < final
    assert "final screen changed immutable self-study join bytes" in workflow
    assert "build/zeref-006/chat-mix.prejoin-heldout-screen.json build/zeref-006/chat-mix.heldout-screen.json" in workflow
    assert "            build/zeref-006/chat-mix.heldout-screen.json\n" in workflow


def _lessons_row(user, assistant, topic):
    return {"source": "zeref-lessons-006", "split": "train",
            "teacher_role": "AUTHORED_BY_EMETH_FOR_CORY",
            "author": "original authored text", "user": user,
            "assistant": assistant, "topic": topic}


def _write_lessons(root, rows):
    lessons_dir = root / "evidence/zeref-lessons-006"
    lessons_dir.mkdir(parents=True, exist_ok=True)
    (lessons_dir / "dialogue.jsonl").write_text(
        "\n".join(map(json.dumps, rows)) + "\n")


def test_gate_screen_drops_query_and_receipt_names_both_screens(tmp_path):
    root = _shelf_root(tmp_path)
    _write_gate(root, _gate_doc(prompts=["what does lantern mean"]))
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    assert receipt["retrieved"] == []
    retrieval = receipt["retrieval"]
    assert retrieval["state"] == "screened_empty"
    assert retrieval["state_reason"] == "query_screened"
    assert retrieval["query_screened_by"] == ["gate"]
    assert retrieval["oracle"]["hash_count"] == 1
    assert len(retrieval["oracle"]["sha256"]) == 64
    assert retrieval["gate"]["items"] == 1
    assert retrieval["gate"]["prompt_hash_count"] == 1
    assert retrieval["gate"]["bigram_hash_count"] == 3
    assert len(retrieval["gate"]["file_sha256"]) == 64
    assert "CHARACTER_PROMPTS" in retrieval["gate"]["coverage_gap"]


def test_missing_gate_screen_fails_closed(tmp_path):
    root = _shelf_root(tmp_path)
    (root / "apps/beastbox-cloud/lib/zeref/heldout-screen.json").unlink()
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    assert receipt["retrieved"] == []
    assert receipt["retrieval"]["state"] == "screen_unavailable"
    assert receipt["retrieval"]["blocker"].startswith(
        "gate_screen_unavailable:")


def test_gate_screen_drops_row_question_not_just_query(tmp_path):
    root = _shelf_root(tmp_path)
    _write_gate(root, _gate_doc(
        prompts=["how does a lantern glow at night"]))
    _write_lessons(root, [_lessons_row(
        "How does a lantern glow at night?",
        "A lantern glows when its flame burns steady inside the case.",
        "lantern-glow")])
    receipt = tc.connecting_receipt(
        "Tell me how a lantern can glow", 1.0, root=root)
    sources = [item["source"] for item in receipt["retrieved"]]
    assert "lessons-006" not in sources
    shelf = receipt["retrieval"]["shelves"]["lessons-006"]
    assert shelf["gate_screened_rows"] == 1
    assert shelf["heldout_screened_rows"] == 1
    assert shelf["rows_scanned"] == 1
    assert shelf["file_sha256"]


def test_answer_bigram_containment_drops_candidate(tmp_path):
    root = _shelf_root(tmp_path)
    # Gate prompt bigrams: purple lantern glows / lantern glows softly /
    # glows softly tonight / softly tonight friend. The lesson answer
    # carries three of the four, over the 0.6 containment bar.
    _write_gate(root, _gate_doc(
        prompts=["purple lantern glows softly tonight friend"]))
    _write_lessons(root, [_lessons_row(
        "What makes a lantern glow?",
        "The purple lantern glows softly tonight in the quiet room.",
        "lantern-glow")])
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    sources = [item["source"] for item in receipt["retrieved"]]
    assert "lessons-006" not in sources
    assert receipt["retrieval"]["bigram_dropped_rows"] == 1
    shelf = receipt["retrieval"]["shelves"]["lessons-006"]
    assert shelf["bigram_dropped_rows"] == 1
    assert shelf["answer_screened_rows"] == 1


def test_answer_below_bigram_bar_still_rides(tmp_path):
    root = _shelf_root(tmp_path)
    _write_gate(root, _gate_doc(
        prompts=["purple lantern glows softly tonight friend"]))
    _write_lessons(root, [_lessons_row(
        "What does lantern mean?",
        "A lantern protects a small flame from the wind.",
        "lantern-meaning")])
    items = tc.retrieve_shelves("What does lantern mean?", root=root)
    assert any(item["source"] == "lessons-006" for item in items)


def test_receipt_states_distinguish_missing_no_match_screened(tmp_path):
    # Missing shelf: screens present, no shelf file at all.
    root = tmp_path / "missing"
    screen_dir = root / "evidence/zeref-self-study"
    screen_dir.mkdir(parents=True)
    (screen_dir / "heldout-hashes.json").write_text(
        json.dumps(_oracle_doc(["f" * 64])))
    _write_gate(root, _gate_doc())
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    assert receipt["retrieval"]["state"] == "missing_shelf"
    assert receipt["retrieval"]["missing_shelves"] >= 1
    assert receipt["retrieval"]["rows_scanned"] == 0

    # No match: shelf present and scanned, nothing relevant.
    root = _shelf_root(tmp_path / "nomatch")
    receipt = tc.connecting_receipt("quantum zebra flux capacitor", 1.0,
                                    root=root)
    assert receipt["retrieved"] == []
    assert receipt["retrieval"]["state"] == "no_match"
    assert receipt["retrieval"]["rows_scanned"] >= 1
    dictionary = receipt["retrieval"]["shelves"]["dictionary-shelf"]
    assert dictionary["present"] is True
    assert dictionary["rows_scanned"] == 1
    assert dictionary["file_sha256"]

    # Screened empty: the only relevant candidate answer is screened.
    root = _shelf_root(tmp_path / "screened")
    (root / "evidence/zeref-dictionary-shelf/entries.jsonl").unlink()
    _write_gate(root, _gate_doc(
        prompts=["purple lantern glows softly tonight friend"]))
    _write_lessons(root, [_lessons_row(
        "What does lantern mean?",
        "The purple lantern glows softly tonight in the quiet room.",
        "lantern-glow")])
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    assert receipt["retrieved"] == []
    assert receipt["retrieval"]["state"] == "screened_empty"
    assert receipt["retrieval"]["state_reason"] == (
        "candidate_answers_screened")


def test_dictionary_definition_outranks_exact_clean_talk_rows(tmp_path):
    root = _shelf_root(tmp_path)
    talk_dir = root / "evidence/zeref-talk-lessons"
    talk_dir.mkdir(parents=True)
    answers = [
        "A lantern is a case that protects a flame and gives light.",
        "A lantern holds a flame safe so the light can shine out.",
        "A lantern is a small lamp with a protected flame inside.",
    ]
    rows = []
    for index, answer in enumerate(answers):
        rows.append({
            "label": "TAUGHT", "mode": "chat",
            "source": "zeref-talk-teacher",
            "license": "same as repository",
            "origin": f"talk-turn:test-{index}",
            "topic": "meaning of lantern",
            "user": "What does lantern mean?",
            "assistant": answer,
            "provenance": {
                "turn_id": f"test-{index}",
                "lesson_hash": hashlib.sha256(json.dumps(
                    {"topic": "meaning of lantern", "question": "What does lantern mean?",
                     "lesson": answer}, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
                "teacher_review_passed": True,
                "teacher_model": "test-teacher",
                "label": "TEACHER_NOT_BEAST_VOICE",
            },
        })
    (talk_dir / "dialogue.jsonl").write_text(
        "\n".join(map(json.dumps, rows)) + "\n")
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    items = receipt["retrieved"]
    assert items[0]["source"] == "dictionary-shelf"
    assert items[0]["rode_because"] == "dictionary_exact_definition"
    assert "protect a flame" in items[0]["text"]
    clean_talk = [item for item in items
                  if item["source"] == "clean-talk-rows"]
    assert 1 <= len(clean_talk) <= 2
    assert len(items) <= tc.MAX_RETRIEVED
    assert all(item.get("rode_because") for item in items)


def test_dedupe_by_key_plus_text_hash_receipted(tmp_path):
    root = _shelf_root(tmp_path)
    _write_lessons(root, [
        _lessons_row("What does lantern mean?",
                     "A lantern protects a flame and gives light.",
                     "lantern-meaning"),
        # Same key, different text: one memory, counted duplicate.
        _lessons_row("What does lantern mean?",
                     "A lantern keeps a flame safe from the wind.",
                     "lantern-meaning"),
        # Same text, different key: one memory, counted duplicate.
        _lessons_row("What does lantern mean?",
                     "A lantern protects a flame and gives light.",
                     "lantern-other"),
    ])
    receipt = tc.connecting_receipt("What does lantern mean?", 1.0,
                                    root=root)
    lessons = [item for item in receipt["retrieved"]
               if item["source"] == "lessons-006"]
    assert len(lessons) == 1
    assert receipt["retrieval"]["duplicate_rows"] >= 2
    shelf = receipt["retrieval"]["shelves"]["lessons-006"]
    assert shelf["duplicate_rows"] >= 2
    assert shelf["candidate_rows"] == 3
