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
