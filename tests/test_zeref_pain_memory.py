import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_pain_memory as pm


def test_pain_bounded_and_labelled():
    p = pm.pain_signal(2.0, 5.0, 9.0, 1.0, 3.0, 4.0)
    assert 0.0 <= p["pain"] <= 1.0
    assert p["label"] == "DERIVED"
    assert p["felt_pain_claim"] is False


def test_stale_sensor_excluded():
    fresh = pm.pain_signal(0.0, 0.0, 1.0, 1.0, 0.0, 0.0)
    stale = pm.pain_signal(0.0, 0.0, 1.0, 3600.0, 0.0, 0.0)
    assert fresh["sensor_fresh"] is True
    assert stale["sensor_fresh"] is False
    assert stale["pain"] == 0.0
    assert "sensor_surprise" not in stale["components"]


def test_novelty_formula():
    nov = pm.novelty_of("sunflower quantum", {"sunflower"},
                        familiarity=1.0)
    assert nov["coverage_gap"] == 0.5
    assert nov["novelty"] == 0.25


def test_relief_is_pain_drop():
    before = pm.pain_signal(1.0, 1.0, None, None, 1.0, 1.0)
    after = pm.pain_signal(0.0, 0.0, None, None, 0.0, 0.0)
    assert pm.relief(before, after) == before["pain"]


def test_corpus_allowlist_no_heldout():
    for _, rel in pm.CORPUS_SOURCES:
        assert "heldout" not in rel
        assert "private" not in rel


def test_exact_pass_only():
    assert pm.exact_pass("PASS\nsupported")
    assert not pm.exact_pass("The answer is PASS")
    assert not pm.exact_pass("FAIL\nPASS")


def test_score_answer_kinds():
    assert pm.score_answer("arithmetic", "It is 4.")["hit"]
    assert pm.score_answer("identity", "I am Zeref, Cory made me")["hit"]
    assert pm.score_answer("recall", "sunflower")["hit"]
    assert pm.score_answer("question", "What do you like?")["hit"]


def test_manifest_kit_guidelines():
    root = Path(__file__).resolve().parents[1]
    manifest = json.loads(
        (root / "memory/instruct-memory/manifest.json").read_text())
    assert manifest["kit"]["head"].startswith("b414724")
    assert manifest["model"]["license"] == "Apache-2.0"
    assert manifest["pain"]["label"] == "DERIVED"
    assert manifest["growth"]["lifetime_ceiling"] is None
    hashes = manifest["kit"]["guideline_hashes"]
    assert hashes["architecture/cosmos_state_ladder.py"].startswith(
        "fa110c52")


def test_ab_pain_gate_with_fake_teacher(monkeypatch):
    corpus = [
        {"source": "lessons-006", "key": "a", "hash": "a" * 64,
         "text": "What do you sense? Light and sound as numbers.",
         "row": {}},
        {"source": "dictionary-shelf", "key": "dictionary:alarm",
         "hash": "b" * 64,
         "text": "alarm: a warning sound that signals danger",
         "row": {"word": "alarm",
                 "definition": "a warning sound that signals danger"}},
        {"source": "dictionary-shelf", "key": "dictionary:zebra",
         "hash": "c" * 64,
         "text": "zebra: a striped wild horse",
         "row": {"word": "zebra",
                 "definition": "a striped wild horse"}},
    ]
    vectors = [[1.0, 0.0], [0.0, 1.0], [0.5, 0.5]]

    def fake_generate(prompt, **kwargs):
        if "first line" in prompt:
            return "PASS\nsupported by memory"
        if "lesson sentence" in prompt:
            return "Light and sound become numbers, labelled honestly."
        return "I sense light and sound as numbers. Zeref and Cory. 4 sunflower?"

    def fake_embed(texts, **kwargs):
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(pm, "hebbian_step",
                        lambda pain, nov, lesson, state=None, step=1: {
                            "receipt": {"weight_delta_norm": 0.0023,
                                        "pain": pain["pain"]},
                            "state": {"step": step}})
    result = pm.run_ab(corpus, vectors, generate=fake_generate,
                       embed=fake_embed)
    assert result["summary"]["pain_on"]["total"] == 8
    assert result["summary"]["pain_off"]["total"] == 8
    senses = result["arms"]["pain_on"][0]
    assert senses["pain_before"]["above_threshold"] is True
    assert senses["retrieved"]
    assert senses["teacher_review_passed"] is True
    assert result["admitted"]
