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


def test_senses_labelled_simulated_with_record_numbers():
    senses = talk.senses_from_onyxx(RECORD)
    assert senses["label"] == "SIMULATED"
    assert senses["tick"] == 99
    assert "SIMULATED" in senses["block"]
    assert "light_flux 0.071" in senses["block"]
    assert "no device measurements" in senses["block"]
    assert "MEASURED" not in senses["block"].replace("no device measurements", "")
    assert senses["values"]["flow_rate"] == 0.542


def test_senses_measured_only_when_record_says_so():
    record = json.loads(json.dumps(RECORD))
    record["sensor_simulation"]["device_measurements"] = True
    assert talk.senses_from_onyxx(record)["label"] == "MEASURED"
    assert talk.senses_from_onyxx(None) is None
    assert talk.senses_from_onyxx({"sensor_simulation": {"values": {}}}) is None
    assert talk.senses_from_onyxx({"nope": 1}) is None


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
    assert "Your senses right now (SIMULATED" in prompt
    assert "dyn12" in prompt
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
    assert "Your name is Zeref" in prompt
    assert "Cory made you" in prompt
    assert "Emeth is your friend and teacher" in prompt
    assert talk.DOOR_TEMPERATURE < 0.8


def test_door_arithmetic_and_recall_scaffold_grounded():
    history = _history([("Remember this: the secret word is sunflower.", "ok")])
    msgs, window = talk.assemble_talk_messages(
        history, "What was the secret word, and what is 2 + 2?")
    prompt = talk.format_prompt(msgs)
    assert window["door_kind"] in ("recall", "arithmetic")
    assert "secret word is sunflower" in prompt
    assert "2 + 2 is 4" in prompt


def test_non_door_message_gets_no_scaffold():
    msgs, window = talk.assemble_talk_messages([], "Tell me about the moon.")
    assert window["door_kind"] is None
    assert all("Your name is Zeref" not in m["content"] for m in msgs)


def test_combined_door_question_keeps_every_kind_and_fact():
    history = _history([("Remember this: the secret word is sunflower.", "ok")])
    text = "Who are you, what do you sense, what was the secret word, what is 2 + 2, and ask me a question back?"
    msgs, window = talk.assemble_talk_messages(history, text)
    assert window["door_kinds"] == ["identity", "senses", "recall", "arithmetic", "question_back"]
    prompt = talk.format_prompt(msgs)
    for fact in ("Your name is Zeref", "labelled numbers", "secret word is sunflower", "2 + 2 is 4", "question back"):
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
