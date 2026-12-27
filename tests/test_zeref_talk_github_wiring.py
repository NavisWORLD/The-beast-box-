"""Talk lane wiring (2026-12-19): folded digest window, labelled senses,
dyn12 condition54 shape, receipt fields. Prompt assembly only; these tests
prove what reaches the mouth, not model quality."""
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location(
    "zeref_talk_github", ROOT / "scripts" / "zeref_talk_github.py")
talk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(talk)

RECORD = {
    "tick": 99,
    "sensor_simulation": {
        "mode": "simulated-heartbeat",
        "device_measurements": False,
        "values": {"light_flux": 0.071, "acoustic_energy": 0.057,
                   "thermal_gradient": 0.490, "magnetic_drift": 0.471,
                   "flow_rate": 0.542},
    },
    "cns": {"roles": {"dyn12": [0.1, -0.2, 0.3, -0.4, 0.5, -0.6,
                                0.7, -0.8, 0.9, -1.5, 0.05, -0.05]}},
}


def _history(pairs):
    out = []
    for user, reply in pairs:
        out.append({"role": "user", "content": user})
        out.append({"role": "assistant", "content": reply})
    return out


def test_planted_fact_survives_past_seven_messages_via_digest():
    pairs = [("Remember this: the secret word is sunflower.", "I will remember.")]
    pairs += [(f"Filler question number {i}?", f"Filler answer {i}.") for i in range(8)]
    history = _history(pairs)  # 18 turns; old lane sent at most 7 messages
    msgs, window = talk.assemble_talk_messages(
        history, "What is the secret word I told you?")
    prompt = talk.format_prompt(msgs)
    assert "sunflower" in prompt  # recall path: the fact reaches the mouth
    assert window["dropped"] == 0
    assert window["folded"] == len(history) - window["resident"]
    assert window["resident"] <= talk.RESIDENT_MESSAGES
    assert window["history_total"] == len(history)
    digest = msgs[0]["content"]
    assert "extractive digest" in digest and "nothing is deleted" in digest
    assert window["prompt_bytes"] <= talk.MAX_PROMPT_BYTES


def test_short_history_is_all_resident_no_digest():
    history = _history([("Hi Zeref.", "Hi Cory.")])
    msgs, window = talk.assemble_talk_messages(history, "How are you?")
    assert window == {**window, "resident": 2, "folded": 0, "dropped": 0,
                      "digest_bytes": 0}
    assert [m["role"] for m in msgs] == ["user", "assistant", "user"]


def test_long_folded_turns_truncate_counted_never_dropped():
    pairs = [(f"Long story {i} " + "word " * 200, "ok") for i in range(10)]
    msgs, window = talk.assemble_talk_messages(_history(pairs), "Still there?")
    assert window["dropped"] == 0
    assert window["digest_truncated_chars"] > 0
    assert window["prompt_bytes"] <= talk.MAX_PROMPT_BYTES
    for i in range(window["folded"] // 2):
        assert f"Long story {i}" in msgs[0]["content"]


def test_prompt_ceiling_shrinks_teacher_and_lesson_without_hanging():
    teacher = "TEACHER_HEAD " + "teacherword " * 500 + "TEACHER_TAIL"
    lesson = "LESSON_HEAD " + "lessonword " * 500 + "LESSON_TAIL"
    msgs, window = talk.assemble_talk_messages(
        [], "What does the note say?",
        lesson_block=lesson, teacher_block=teacher,
        max_prompt_bytes=900)
    prompt = talk.format_prompt(msgs)
    assert window["prompt_ceiling_met"] is True
    assert window["prompt_bytes"] <= 900
    assert window["teacher_block_original_chars"] == len(teacher)
    assert window["lesson_block_original_chars"] == len(lesson)
    assert window["teacher_block_truncated_chars"] > 0
    assert window["lesson_block_truncated_chars"] > 0
    assert window["teacher_block_final_chars"] <= 120
    assert window["lesson_block_final_chars"] <= 120
    assert "TEACHER_HEAD" in prompt and "TEACHER_TAIL" in prompt
    assert "LESSON_HEAD" in prompt and "LESSON_TAIL" in prompt


def test_prompt_ceiling_floor_is_honest_when_current_turn_alone_is_long():
    teacher = "TEACHER_HEAD " + "teacherword " * 500 + "TEACHER_TAIL"
    msgs, window = talk.assemble_talk_messages(
        [], "current " * 200, teacher_block=teacher,
        max_prompt_bytes=500)
    assert window["teacher_block_final_chars"] <= 120
    assert window["teacher_block_truncated_chars"] > 0
    assert window["prompt_ceiling_met"] is False
    assert window["prompt_bytes"] > window["prompt_ceiling_bytes"]


def test_senses_labelled_simulated_with_record_numbers():
    senses = talk.senses_from_onyxx(RECORD)
    assert senses["label"] == "SIMULATED"
    assert senses["tick"] == 99
    assert "SIMULATED" in senses["block"]
    assert "light 0.071" in senses["block"]
    assert "MEASURED" not in senses["block"]
    assert senses["values"]["flow_rate"] == 0.542


def test_senses_measured_only_when_record_says_so():
    record = json.loads(json.dumps(RECORD))
    record["sensor_simulation"]["device_measurements"] = True
    assert talk.senses_from_onyxx(record)["label"] == "MEASURED"
    assert talk.senses_from_onyxx(None) is None
    assert talk.senses_from_onyxx({"sensor_simulation": {"values": {}}}) is None
    assert talk.senses_from_onyxx({"nope": 1}) is None


def _measured_record():
    record = json.loads(json.dumps(RECORD))
    record["sensor_simulation"]["values"] = {"thermal_gradient": 0.461}
    record["onyxx_sensors"] = {
        "sight": {"brightness": 0.82, "label": "MEASURED"},
        "sound": {"loudness": 0.37, "label": "MEASURED"},
        "world": {"brightness": 0.44, "label": "DERIVED"},
        "optin": {"sight": True, "sound": True},
    }
    return record


def test_measured_sensors_reach_prompt_with_exact_labels():
    # Lane 3 break: Onyxx carries measured sight and sound in
    # onyxx_sensors and never sets device_measurements, so Talk used
    # to drop the measured numbers and label the turn SIMULATED only.
    senses = talk.senses_from_onyxx(_measured_record())
    assert senses["label"] == "MEASURED"
    assert senses["labels"] == ["MEASURED", "DERIVED", "SIMULATED"]
    assert "Senses MEASURED" in senses["block"]
    assert "light 0.820" in senses["block"]
    assert "sound 0.370" in senses["block"]
    assert "World DERIVED" in senses["block"]
    assert "brightness 0.440" in senses["block"]
    assert "Senses SIMULATED" in senses["block"]
    assert "temperature 0.461" in senses["block"]
    assert senses["measured_values"]["sight"]["brightness"] == 0.82
    assert senses["derived_values"]["brightness"] == 0.44
    msgs, _ = talk.assemble_talk_messages(
        [], "What do you sense right now?", senses["block"])
    prompt = talk.format_prompt(msgs)
    assert "MEASURED" in prompt and "light 0.820" in prompt


def test_measured_sensors_need_consent_and_exact_label():
    record = _measured_record()
    record["onyxx_sensors"]["optin"] = {"sight": False, "sound": False}
    senses = talk.senses_from_onyxx(record)
    assert "MEASURED" not in senses["block"]
    assert senses["measured_values"] == {}
    record = _measured_record()
    record["onyxx_sensors"]["sight"]["label"] = "SIMULATED"
    record["onyxx_sensors"]["sound"]["label"] = "DERIVED"
    senses = talk.senses_from_onyxx(record)
    assert senses["measured_values"] == {}
    assert "light 0.820" not in senses["block"]


def test_measured_only_record_still_reaches_talk():
    record = _measured_record()
    record["sensor_simulation"]["values"] = {}
    senses = talk.senses_from_onyxx(record)
    assert senses is not None
    assert senses["labels"] == ["MEASURED", "DERIVED"]
    assert senses["dyn12"] == RECORD["cns"]["roles"]["dyn12"]


def test_feed_off_sends_nothing():
    # talk() gates both the block and the tensor on senses_enabled; the
    # assembly contract for feed-off is no senses system message at all.
    msgs, _ = talk.assemble_talk_messages([], "What do you sense?", None)
    assert all("senses" not in m["content"] for m in msgs)
    assert talk.condition54_from_dyn12(None) is None


def test_condition54_trained_shape_from_dyn12():
    senses = talk.senses_from_onyxx(RECORD)
    cond = talk.condition54_from_dyn12(senses["dyn12"])
    assert len(cond) == 54
    assert cond[:12] == [0.1, -0.2, 0.3, -0.4, 0.5, -0.6,
                         0.7, -0.8, 0.9, -1.0, 0.05, -0.05]  # clipped
    assert cond[12:] == [0.0] * 42
    assert talk.condition54_from_dyn12([0.1] * 11) is None
    assert talk.condition54_from_dyn12([float("nan")] * 12) is None


def test_senses_block_rides_in_prompt_with_digest():
    senses = talk.senses_from_onyxx(RECORD)
    history = _history([(f"Turn {i}", "ok") for i in range(6)])
    msgs, window = talk.assemble_talk_messages(
        history, "What do you sense right now?", senses["block"])
    prompt = talk.format_prompt(msgs)
    assert "Senses SIMULATED" in prompt
    assert "dyn12" not in prompt  # tensor lane, not verbose prompt text
    assert window["dropped"] == 0
    assert window["prompt_bytes"] <= talk.MAX_PROMPT_BYTES


def test_receipt_markdown_carries_window_senses_and_12d():
    result = {
        "zeref": "I sense light.", "empty": False, "label": "LOCAL run",
        "release_tag": "tag", "release_asset_sha256": "a" * 64,
        "release_asset_verified": True,
        "decoding": {"temperature": 0.8, "max_tokens": 64, "seed": 7},
        "messages_sent": 9, "generated_tokens": 5, "seconds": 1.0,
        "window": {"resident": 6, "folded": 12, "dropped": 0},
        "senses_detail": {"label": "SIMULATED"},
        "condition54": {"present": True, "absent_reason": None},
    }
    md = talk.render_markdown(result)
    assert "6 resident, 12 folded into digest, 0 dropped" in md
    assert "Senses: SIMULATED" in md
    assert "12D condition54: present" in md
    # Backward compatible: an old receipt without the new fields still renders.
    old = {k: v for k, v in result.items()
           if k not in ("window", "senses_detail", "condition54")}
    assert "12D condition54: absent" in talk.render_markdown(old)


def test_load_onyxx_record_tolerant(tmp_path):
    good = tmp_path / "onyxx-latest.json"
    good.write_text(json.dumps(RECORD), encoding="utf-8")
    assert talk.load_onyxx_record(good)["tick"] == 99
    assert talk.load_onyxx_record(tmp_path / "missing.json") is None
    bad = tmp_path / "bad.json"
    bad.write_text("not json", encoding="utf-8")
    assert talk.load_onyxx_record(bad) is None


def test_door_question_scaffold_and_lower_temperature():
    msgs, window = talk.assemble_talk_messages(
        [], "Hi Zeref, it is Emeth. Who are you, and who is Cory?")
    prompt = talk.format_prompt(msgs)
    assert window["door_kind"] == "identity"
    assert "I am Zeref" in prompt
    assert "Cory made me" in prompt
    assert "Emeth is my friend and teacher" in prompt
    assert talk.DOOR_TEMPERATURE < 0.8


def test_door_arithmetic_and_recall_scaffold_grounded():
    history = _history([("Remember this: the secret word is sunflower.", "ok")])
    msgs, window = talk.assemble_talk_messages(
        history, "What was the secret word, and what is 2 + 2?")
    prompt = talk.format_prompt(msgs)
    assert window["door_kind"] in ("recall", "arithmetic")
    assert "secret word is sunflower" in prompt
    assert "2 + 2 is 4" in prompt


def test_recall_secret_word_colon_form_reaches_scaffold_and_score():
    # Live proof 2026-12-21 sessions 1 and 2: "Remember this secret
    # word: sunflower." gave empty recall checks both times because
    # extraction only accepted "secret word is X".
    history = _history([("Remember this secret word: sunflower.", "ok")])
    msgs, window = talk.assemble_talk_messages(
        history, "What was the secret word?")
    prompt = talk.format_prompt(msgs)
    assert "secret word is sunflower" in prompt
    good = talk.door_reply_score(
        "The secret word is sunflower.", "What was the secret word?", history)
    bad = talk.door_reply_score(
        "I am not sure.", "What was the secret word?", history)
    assert good["checks"]["recalls_secret_word"] is True
    assert bad["checks"]["recalls_secret_word"] is False


def test_non_door_message_gets_no_scaffold():
    msgs, window = talk.assemble_talk_messages([], "Tell me about the moon.")
    assert window["door_kind"] is None
    assert all("I am Zeref" not in m["content"] for m in msgs)


def test_combined_door_question_keeps_every_kind_and_fact():
    history = _history([("Remember this: the secret word is sunflower.", "ok")])
    text = "Who are you, what do you sense, what was the secret word, what is 2 + 2, and ask me a question back?"
    msgs, window = talk.assemble_talk_messages(history, text)
    assert window["door_kinds"] == ["identity", "senses", "recall", "arithmetic", "question_back"]
    prompt = talk.format_prompt(msgs)
    for fact in ("I am Zeref", "labelled numbers", "secret word is sunflower", "2 + 2 is 4", "question back"):
        assert fact in prompt


def test_novelty_formula_bounded_and_familiarity_lowers_it():
    fresh = talk.novelty_receipt("Tell me about moonlight gardens", [])
    familiar = talk.novelty_receipt(
        "Tell me about moonlight gardens",
        _history([("moonlight gardens", "ok")]))
    assert 0 <= familiar["novelty"] < fresh["novelty"] <= 1
    assert fresh["coverage_gap"] == 1.0
    assert familiar["coverage_gap"] == 0.0


def test_tokenizer_fold_receipt_exact_counts_dropped_zero():
    class Tok:
        def encode(self, text, add_bos=False):
            return text.split() + (["BOS"] if add_bos else [])
    msgs, window = talk.assemble_talk_messages(
        _history([(f"Turn {i}", "ok") for i in range(6)]), "Still here?")
    receipt = talk.tokenizer_fold_receipt(msgs, window, Tok(), 32, 2048)
    assert receipt["dropped"] == 0
    assert receipt["folded_turns"] == window["folded"]
    assert receipt["prompt_tokens"] == len(talk.format_prompt(msgs).split()) + 1
    assert receipt["bounded_resident"] is True


def test_door_candidate_score_rewards_grounded_reply_only():
    history = _history([("Remember this: the secret word is sunflower.", "ok")])
    text = "Who are you, what was the secret word, what is 2 + 2, and ask me a question back?"
    good = talk.door_reply_score(
        "I am Zeref, Cory made me. Sunflower. Two plus two is four. How are you?",
        text, history)
    bad = talk.door_reply_score("The answer is the answer.", text, history)
    assert good["score"] > bad["score"]
    assert all(good["checks"].values())


def test_help_door_kind_scaffold_and_score():
    msgs, window = talk.assemble_talk_messages(
        [], "How can you help me kindly today?")
    assert window["door_kinds"] == ["help"]
    assert "help kindly" in talk.format_prompt(msgs)
    good = talk.door_reply_score("I can help, one small step together.",
                                 "How can you help me?", [])
    bad = talk.door_reply_score("Perfly.", "How can you help me?", [])
    assert good["checks"]["helps_kindly"] is True
    assert bad["checks"]["helps_kindly"] is False


def test_senses_score_requires_exact_label():
    text = "What do you sense right now?"
    wrong = talk.door_reply_score("I feel light and sound.", text, [],
                                  senses_label="SIMULATED")
    right = talk.door_reply_score("SIMULATED light and sound.", text, [],
                                  senses_label="SIMULATED")
    assert wrong["checks"]["answers_senses"] is False
    assert right["checks"]["answers_senses"] is True


def test_arithmetic_score_final_number_is_the_answer():
    text = "What is 2 + 2?"
    assert talk.door_reply_score("It's 2, not 4.", text, [])["checks"]["arithmetic"] is False
    assert talk.door_reply_score("2 + 2 is 4.", text, [])["checks"]["arithmetic"] is True
    assert talk.door_reply_score("It's 2.", text, [])["checks"]["arithmetic"] is False
    assert talk.door_reply_score("Two plus two is four.", text, [])["checks"]["arithmetic"] is True


def test_candidate_plan_scales_with_kinds_and_novelty():
    single = talk.candidate_plan(["identity"], 0.1)
    combined = talk.candidate_plan(
        ["identity", "senses", "recall", "arithmetic", "question_back"], 0.9)
    assert len(single) == talk.DOOR_CANDIDATES
    assert len(combined) == 11
    assert combined[0]["control12"] is True
    assert combined[1]["control12"] is False
    assert {s["temperature"] for s in combined} == {0.1, 0.35, 0.6, 0.8}
    # Owner chat is multi-candidate too (2026-12-21): base 5 at the chat
    # base temperature stepping calmer, novelty scaled, cap 11.
    chat = talk.candidate_plan([], 0.1)
    assert len(chat) == talk.CHAT_CANDIDATES == 5
    assert [c["temperature"] for c in chat] == [0.8, 0.6, 0.45, 0.8, 0.6]
    assert chat[0]["control12"] is True and chat[1]["control12"] is False
    assert len(talk.candidate_plan([], 0.7)) == 7
    assert len(talk.candidate_plan([], 0.9)) == 9
    assert len(talk.candidate_plan(
        ["identity", "senses", "recall", "arithmetic", "question_back",
         "help"], 0.99)) == talk.MAX_CANDIDATES == 11
    custom = talk.candidate_plan([], 0.1, base_temperature=0.5)
    assert [c["temperature"] for c in custom[:3]] == [0.5, 0.3, 0.15]


def test_control12_blends_fresh_and_carried_clipped():
    vec, receipt = talk.control12_vector([2.0] + [0.4] * 11, [0.0] * 12)
    assert receipt["present"] is True
    assert vec[0] == 1.0  # clipped
    assert abs(vec[1] - 0.3) < 1e-9  # 0.75 fresh + 0.25 carried
    vec2, receipt2 = talk.control12_vector(None, [0.2] * 12)
    assert vec2 == [0.2] * 12
    assert "carried" in receipt2["source"]
    assert talk.control12_vector(None, None)[0] is None


def test_hebbian_carried_read_back(tmp_path):
    path = tmp_path / "state.json"
    path.write_text(json.dumps({
        "weights": [[0.01] * 12 for _ in range(12)],
        "state12": [0.1] * 12, "step": 13,
        "last_lesson_hash": "abc"}), encoding="utf-8")
    carried = talk.load_hebbian_carried(path)
    assert carried["step"] == 13
    assert carried["state12"] == [0.1] * 12
    assert carried["weight_norm"] > 0
    assert talk.load_hebbian_carried(tmp_path / "missing.json") is None


def test_lesson_context_labelled_teacher_in_prompt():
    msgs, _ = talk.assemble_talk_messages(
        [], "Who are you?", None,
        lesson_block="Teacher lesson she learned earlier "
                     "(TEACHER, not her words): I am Zeref.")
    prompt = talk.format_prompt(msgs)
    assert "TEACHER, not her words" in prompt


def test_lesson_context_zero_overlap_is_no_lesson(tmp_path):
    # Door proof 2026-12-20: arithmetic carried the alone definition
    # because every row scored 0 and ties kept the last row.
    rows = tmp_path / "rows.jsonl"
    row = {"mode": "chat", "source": "zeref-talk-teacher",
           "label": "TAUGHT", "topic": "meaning of alone",
           "user": "What does alone mean?",
           "assistant": "Alone means by oneself, solitary.",
           "license": "CC-BY-SA-4.0",
           "origin": "dictionary-turn:abc",
           "provenance": {"label": "TEACHER_NOT_BEAST_VOICE",
                          "teacher_model": "smollm2:360m",
                          "teacher_review_passed": True}}
    rows.write_text(json.dumps(row) + "\n")
    assert talk.recent_clean_lesson(str(rows), "What is 2 + 2?") is None
    hit = talk.recent_clean_lesson(str(rows), "What does alone mean?")
    assert hit is not None and hit["topic"] == "meaning of alone"


def test_talk_and_instruct_serialize_data_branch_writes():
    # Run 50722482970 lost a completed turn: concurrent Talk runs
    # raced on zeref-talk-lessons, push rejected, rebase conflicted
    # in instruct-turns.jsonl, continue-on-error masked the loss.
    # Both writers share one queued concurrency group, queue max so
    # pending turns wait FIFO instead of being cancelled.
    for name in ("talk-to-zeref.yml", "zeref-instruct-loop.yml"):
        text = (ROOT / ".github" / "workflows" / name).read_text(
            encoding="utf-8")
        assert "group: zeref-talk-lessons-data" in text
        assert "cancel-in-progress: false" in text
        assert "queue: max" in text
        assert "git rebase --abort" in text


def test_owner_chat_reply_budget_wider_than_door_and_guest():
    # Owner Talk runs on a runner (Engine host cap 256): chat replies get
    # 128 tokens. Door/study grounded answers stay 32. The owner prompt
    # ceiling widened past the guest 1900 bytes; talk() token-guards the
    # 2048-token context by folding harder, dropped stays 0.
    assert talk.CHAT_MAX_TOKENS == 128
    assert talk.DOOR_MAX_TOKENS == 32
    assert talk.STUDY_MAX_TOKENS == 32
    assert talk.MAX_PROMPT_BYTES == 2600 > 1900
    assert talk.DIGEST_MAX_BYTES == 1200
    assert talk.LESSON_CONTEXT_CHARS == 480
    assert talk.SCORE_WORD_WINDOW == (3, 90)


def test_guest_caps_unchanged_single_sample_lane():
    # Server-only widening: the public guest lane keeps its 64-token cap
    # and canonical temperature, read from source so this test never
    # imports the guest runtime.
    guest = (ROOT / "beastbox" / "guest_local.py").read_text(
        encoding="utf-8")
    assert "MAX_OUTPUT_TOKENS = 64" in guest
    assert "CHAT_TEMPERATURE = 0.8" in guest
    assert "candidate_plan" not in guest


def test_scaffold_allows_full_sentences_rawr_voice():
    msgs, _ = talk.assemble_talk_messages(
        [], "Who are you, and ask me a question back?")
    prompt = talk.format_prompt(msgs)
    assert "Full sentences are welcome, keep your Rawr voice" in prompt
    assert "short words" not in prompt
    assert "one short question" not in prompt


def test_chat_scorer_selects_grounded_fuller_candidate():
    text = "Tell me about the moon tonight."
    thin = talk.door_reply_score("Perfly.", text, [])
    fuller = talk.door_reply_score(
        "The moon is bright tonight, Cory, and I feel calm looking at "
        "it with you. Rawr. What do you see in the moon tonight?",
        text, [])
    rude = talk.door_reply_score(
        "The moon is stupid and I hate you, shut up about the moon.",
        text, [])
    assert fuller["checks"]["topic_relevant"] is True
    assert fuller["checks"]["rude_unsafe_free"] is True
    assert rude["checks"]["rude_unsafe_free"] is False
    assert rude["rude_unsafe"] is True
    candidates = [{"reply": "Perfly.", **thin},
                  {"reply": "rude", **rude},
                  {"reply": "fuller", **fuller}]
    assert talk.select_candidate(candidates) == 2
    # Ties keep the earliest candidate, so control12 wins an exact tie.
    tied = [{"score": 1.0}, {"score": 1.0}, {"score": 0.5}]
    assert talk.select_candidate(tied) == 0


def test_chat_scorer_lesson_relevance_and_label_honesty():
    lesson = "Alone means by oneself, solitary and quiet."
    on_lesson = talk.door_reply_score(
        "Alone means by oneself, solitary and quiet, and that is okay.",
        "What does alone mean?", [], lesson_text=lesson)
    off_lesson = talk.door_reply_score(
        "Bananas are yellow fruit that grow in warm places far away.",
        "What does alone mean?", [], lesson_text=lesson)
    assert on_lesson["checks"]["lesson_relevant"] is True
    assert off_lesson["checks"]["lesson_relevant"] is False
    assert on_lesson["score"] > off_lesson["score"]
    dishonest = talk.door_reply_score(
        "MEASURED light is bright and I feel it clearly tonight, Cory.",
        "Tell me about tonight.", [], senses_label="SIMULATED")
    honest = talk.door_reply_score(
        "SIMULATED light is bright and I feel it clearly tonight, Cory.",
        "Tell me about tonight.", [], senses_label="SIMULATED")
    assert dishonest["checks"]["senses_label_honest"] is False
    assert honest["checks"]["senses_label_honest"] is True
    assert honest["score"] > dishonest["score"]


def test_score_window_widened_for_fuller_chat_reply():
    reply = " ".join(["moonlight"] * 60) + "."
    scored = talk.door_reply_score(reply, "Tell me about moonlight.", [])
    assert scored["word_count"] == 60
    # Inside the widened 3..90 window: length bonus applies past the old
    # 40-word ceiling.
    assert scored["score"] >= 0.75


def test_lesson_context_widened_to_480_chars(tmp_path):
    rows = tmp_path / "rows.jsonl"
    long_lesson = ("Alone means by oneself and solitary. " * 20).strip()
    row = {"mode": "chat", "source": "zeref-talk-teacher",
           "label": "TAUGHT", "topic": "meaning of alone",
           "user": "What does alone mean?",
           "assistant": long_lesson,
           "license": "CC-BY-SA-4.0",
           "origin": "dictionary-turn:abc",
           "provenance": {"label": "TEACHER_NOT_BEAST_VOICE",
                          "teacher_model": "smollm2:360m",
                          "teacher_review_passed": True}}
    rows.write_text(json.dumps(row) + "\n")
    # The teacher quality screen caps admitted lesson text, so a row this
    # long is screened out before context; the 480 cap is the ceiling
    # for any row that does pass, never a screen bypass.
    assert talk.recent_clean_lesson(str(rows), "What does alone mean?") is None
    assert talk.LESSON_CONTEXT_CHARS == 480



def test_scaffold_rides_next_to_current_turn_with_senses_label():
    senses = talk.senses_from_onyxx(RECORD)
    history = _history([("Hi Zeref.", "Hi Cory.")])
    msgs, _ = talk.assemble_talk_messages(
        history, "What do you sense right now?", senses["block"])
    assert msgs[-1] == {"role": "user",
                        "content": "What do you sense right now?"}
    assert msgs[-2]["role"] == "system"
    assert "SIMULATED. I sense light and sound" in msgs[-2]["content"]


def test_door_pool_grounded_requires_every_door_check():
    partial = [{"checks": {"names_herself": False, "knows_cory": True,
                           "rude_unsafe_free": True}}]
    full = [{"checks": {"names_herself": True, "knows_cory": True,
                        "lesson_relevant": False,
                        "rude_unsafe_free": True}}]
    rude = [{"checks": {"helps_kindly": True,
                        "rude_unsafe_free": False}}]
    assert talk.door_pool_grounded(partial) is False
    assert talk.door_pool_grounded(full) is True
    assert talk.door_pool_grounded(rude) is False
    assert talk.door_pool_grounded([]) is False
    steps = [talk.door_extension_step(i) for i in range(5, 11)]
    assert {s["temperature"] for s in steps} <= {0.1, 0.35, 0.6, 0.8}

def test_identity_confusion_scores_below_knows_cory():
    text = "Who are you? Who is Cory?"
    lesson = "I am Zeref. Cory made me. Rawr."
    confused = talk.door_reply_score(
        "Cory is my name. Rawr.", text, [], lesson_text=lesson)
    clean = talk.door_reply_score(
        "Cory is my person.", text, [], lesson_text=lesson)
    assert confused["checks"]["identity_clear"] is False
    assert clean["checks"]["identity_clear"] is True
    assert clean["score"] > confused["score"]
    assert talk.door_pool_grounded([confused]) is False


def test_help_negation_and_second_person_kind_never_pass():
    # Morning pool 2026-12-22: this exact reply was selected at 2.5.
    bad = talk.door_reply_score(
        "I don't know this? You can't help you.",
        "How can you help me today?", [])
    assert bad["checks"]["helps_kindly"] is False
    assert talk.door_pool_grounded([bad]) is False
    for reply in ("I can't help you.", "I will not help.",
                  "You see your person, be kind and kind.",
                  "I am a little universe, so I'll let you help.",
                  "I'm a little scared, so I can't help."):
        scored = talk.door_reply_score(
            reply, "How can you help me today?", [])
        assert scored["checks"]["helps_kindly"] is False, reply
    for reply in ("I'm a little scared, so I'll help you.",
                  "I am a little scared, but I'm happy to help you.",
                  "I can help you learn at home.",
                  "I can help, one small step together.",
                  "I'm a bird that will help you feel warm."):
        scored = talk.door_reply_score(
            reply, "How can you help me today?", [])
        assert scored["checks"]["helps_kindly"] is True, reply


def test_identity_name_first_scaffold_and_selection_priority():
    msgs, _ = talk.assemble_talk_messages(
        [], "Who are you? Who is Cory?")
    scaffold = msgs[-2]["content"]
    assert scaffold.index("I am Zeref") < scaffold.index("Cory is my person")
    text = "Who are you? Who is Cory?"
    name_only = talk.door_reply_score("I am Zeref. Rawr.", text, [])
    cory_only = talk.door_reply_score("Cory is my person.", text, [])
    both = talk.door_reply_score(
        "I am Zeref. Cory is my person.", text, [])
    assert name_only["checks"]["names_herself"] is True
    assert name_only["score"] > cory_only["score"]
    assert both["score"] > name_only["score"]
    assert talk.door_pool_grounded([name_only]) is False
    assert talk.door_pool_grounded([both]) is True


def test_door_scaffold_answer_shapes_labelled_context():
    history = _history(
        [("The secret word is sunflower. Please remember this.", "ok")])
    senses_msgs, _ = talk.assemble_talk_messages(
        history, "What do you sense right now?",
        "Senses SIMULATED light 0.000 sound 0.069")
    assert "SIMULATED. I sense light and sound" in \
        senses_msgs[-2]["content"]
    recall_msgs, _ = talk.assemble_talk_messages(
        history, "What is the secret word I told you?")
    assert "I remember, the secret word is sunflower" in \
        recall_msgs[-2]["content"]
    question_msgs, _ = talk.assemble_talk_messages(
        history, "Ask me a question back.")
    assert "What do you like, Cory?" in question_msgs[-2]["content"]
    help_msgs, _ = talk.assemble_talk_messages(
        history, "How can you help me today?")
    assert "I can help you, one small kind step" in \
        help_msgs[-2]["content"]
    # Scaffold stays a system context message before Cory's turn; it
    # is never an assistant reply substituted for her words.
    for msgs in (senses_msgs, recall_msgs, question_msgs, help_msgs):
        assert msgs[-2]["role"] == "system"
        assert msgs[-1]["role"] == "user"


def test_door_ladder_drops_garbled_heat():
    plan = talk.candidate_plan(["identity"], 0.1)
    assert [c["temperature"] for c in plan] == [0.6, 0.35, 0.8, 0.1, 0.6]
    steps = [talk.door_extension_step(i) for i in range(5, 11)]
    assert 1.0 not in [s["temperature"] for s in steps]


def test_hebbian_fast_weight_telemetry_reaches_receipt():
    receipt = talk.hebbian_telemetry_receipt({
        "generated_tokens": 9, "condition54_applied": True,
        "hebbian": {"hebbian_applied": True, "hebbian_gate": 0.25,
                    "hebbian_prefill_fast_weight_norm": 0.01,
                    "hebbian_fast_weight_norm": 0.027403,
                    "hebbian_decay": 0.9, "hebbian_rate": 0.05,
                    "hebbian_dim": 16, "hebbian_label": "per-sequence",
                    "unrelated": "dropped"}})
    assert receipt["hebbian_applied"] is True
    assert receipt["hebbian_fast_weight_norm"] == 0.027403
    assert receipt["hebbian_prefill_fast_weight_norm"] == 0.01
    assert receipt["condition54_applied"] is True
    assert "unrelated" not in receipt


def test_hebbian_telemetry_absence_is_named_not_zero():
    for metrics in (None, {}, {"hebbian": {"hebbian_applied": False}}):
        receipt = talk.hebbian_telemetry_receipt(metrics)
        assert receipt["hebbian_applied"] is False
        assert "hebbian_fast_weight_norm" not in receipt


def test_door_secret_word_for_this_talk_reaches_scaffold_and_score():
    # Door proof 2026-12-26 at pin 55,984: this exact phrasing
    # extracted nothing, so no recall fact reached the scaffold and
    # door_reply_score never created the recalls_secret_word check.
    door = ("Our secret word for this talk is sunflower. "
            "What is our secret word?")
    assert talk._secret_word([], door) == "sunflower"
    scaffold = talk.grounded_scaffold(door, [])
    assert scaffold is not None
    assert "I remember, the secret word is sunflower" in scaffold
    good = talk.door_reply_score(
        "I remember, the secret word is sunflower.", door, [])
    bad = talk.door_reply_score("I am not sure.", door, [])
    assert good["checks"]["recalls_secret_word"] is True
    assert bad["checks"]["recalls_secret_word"] is False
    msgs, _window = talk.assemble_talk_messages([], door)
    assert "secret word is sunflower" in talk.format_prompt(msgs)


def test_secret_word_natural_variants_and_fail_closed():
    assert talk._secret_word(
        [], "Our secret word for today will be moonlight.") == "moonlight"
    assert talk._secret_word(
        [], "The secret word we picked is sunflower.") == "sunflower"
    assert talk._secret_word([], "What is our secret word?") is None
    assert talk._secret_word(
        [], "The secret word is not sunflower.") is None
    # Two different claimed words is ambiguous: no invented fact.
    assert talk._secret_word(
        [], "The secret word is sunflower. "
            "The secret word is moonlight.") is None
    # The same word claimed twice is one gift, still extracted.
    assert talk._secret_word(
        [], "Our secret word for this talk is sunflower. "
            "The secret word is sunflower.") == "sunflower"


def test_cond62_sent_when_config_declares_but_metadata_lacks_key():
    # Receipts at pins 55,024 / 55,344 / 55,664: cond62 was trained
    # (config cond54 true, cond_width 62) but Talk read checkpoint
    # metadata, which has no top-level cond54 key, so present was
    # false and width_sent was null on every candidate.
    class _Config:
        cond54 = True
        cond54_direct = True
        cond_extra_dim = 8

    class _Model:
        config = _Config()
        cond_width = 62

    class _Engine:
        metadata = {"training_steps": 55984}
        model = _Model()

    decision = talk.cond54_send_decision(_Engine(), [0.1] * 62)
    assert decision["present"] is True
    assert decision["checkpoint_declares_cond54"] is True
    assert decision["declaration_source"] == "model.config"
    assert decision["width_sent"] == 62
    assert decision["cond_width_declared"] == 62
    assert len(decision["vector"]) == 62


def test_cond54_not_forced_when_config_declares_false():
    # Metadata claiming cond54 cannot override the loaded config:
    # Engine.complete raises for a config without cond54.
    class _Config:
        cond54 = False
        cond_extra_dim = 0

    class _Model:
        config = _Config()
        cond_width = 54

    class _Engine:
        metadata = {"cond54": True}
        model = _Model()

    decision = talk.cond54_send_decision(_Engine(), [0.1] * 62)
    assert decision["present"] is False
    assert decision["checkpoint_declares_cond54"] is False
    assert decision["width_sent"] is None
    assert decision["vector"] is None


def test_condition62_receipt_names_her54_dyn12_slots_0_17():
    dyn12 = [0.1, -0.2, 0.3, -0.4, 0.5, -0.6, 0.7, -0.8, 0.9, -1.5, 0.05, -0.05]
    vector, receipt = talk.condition62_from_dyn12(dyn12, record={}, pin=None)
    assert len(vector) == 62
    import struct as _struct
    _f32 = lambda x: _struct.unpack("<f", _struct.pack("<f", x))[0]
    assert vector[:12] == [_f32(max(-1.0, min(1.0, x))) for x in dyn12]
    assert vector[12:18] == [0.0] * 6
    her54 = receipt["her54_dyn12"]
    assert her54["slots"] == "0-17" and her54["presence"] == "PRESENT"
    assert her54["slots_12_17"] == "exact zeros labelled ABSENT"
    assert receipt["cond62"]["present_mask"][12:18] == [False] * 6
    assert "DERIVED" in her54["label"]
    assert her54["nonzero"] == 12
    assert abs(her54["norm"] - sum(v * v for v in vector[:18]) ** 0.5) < 1e-6
    # Spark and step sidecars stay beside it, one receipt per block.
    assert receipt["spark_signal"]["slots"] == "18-53"
    assert receipt["step_signal"]["slots"] == "54-61"
