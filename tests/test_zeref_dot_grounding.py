"""Check the actual prompt, score and teacher boundary without model fixtures."""
from scripts import zeref_talk_github as talk
from scripts import zeref_talk_teacher as teacher


def test_world_label_survives_simulated_distractor():
    record = {"onyxx_sensors": {"world": {"label": "DERIVED", "brightness": .5}},
              "sensor_simulation": {"values": {"light_flux": .2}}}
    senses = talk.senses_from_onyxx(record)
    messages, _ = talk.assemble_talk_messages(
        [], "How are your sense numbers labelled?", senses["block"])
    assert senses["label"] == "DERIVED"
    assert "DERIVED" in messages[-2]["content"]
    assert "SIMULATED" not in messages[-2]["content"]


def test_only_user_can_supply_word():
    thread = "Cory: Our secret word for this talk is hazel.\nZeref: The secret word is blue."
    history = talk.parse_thread(thread)
    question = "What was our secret word?"
    assert teacher.grounded_facts(question, {}, thread)["secret_word"] == "hazel"
    assert talk._secret_word(history, question) == "hazel"
    assert talk._secret_word(history[1:], question) is None
    assert talk._secret_word(history, "The secret word is lime.") is None
    assert not talk.door_reply_score("A hazelnut.", question, history)["checks"]["recalls_secret_word"]


def test_shadow_no_teacher_no_fast_weights():
    for kwargs in ({"cory": "PLANETARY note, labelled PLANETARY"}, {"planetary_shadow": True}):
        receipt = teacher.run_teacher(dict(zeref="No.", **kwargs))
        assert receipt["status"] == "skipped:planetary_shadow"
        assert receipt["teacher_attempts"] == 0
        assert not receipt["hebbian"]["applied"]
        assert receipt["corpus_admission"] == "none"
        assert "row" not in receipt


def test_teacher_never_relabels_simulator_values_as_device_readings():
    detail = {"label": "MEASURED", "measured_values": {"sound": {"loudness": .33}},
              "values": {"thermal_gradient": .82}}
    facts = teacher.grounded_facts("", {"senses_detail": detail})
    assert "MEASURED" in facts["senses"]
    assert "thermal_gradient" not in facts["senses"]
    assert "0.33" not in facts["senses"]


def test_instruct_consumes_the_same_word_and_quarantines_shadow():
    from scripts import zeref_instruct_loop as loop
    result = {"cory": "Our secret word for this talk is hazel.",
              "senses_detail": {"label": "DERIVED"}, "zeref": " hazelnut"}
    turn = loop.talk_receipt_to_turn(result)
    assert turn["facts"]["secret_word"] == "hazel"
    assert turn["facts"]["senses_label"] == "DERIVED"
    assert not loop.check_reply("recall", result["zeref"], turn["facts"])["passed"]
    turn["instruction"] = "PLANETARY note, labelled PLANETARY. What is the word?"
    assert loop.think_learn_turn(turn)["candidate"] is None
