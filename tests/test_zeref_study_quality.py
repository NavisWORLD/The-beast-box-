import sys\nfrom pathlib import Path\n\nROOT = Path(__file__).resolve().parents[1]\nsys.path.insert(0, str(ROOT / "scripts"))\n\nfrom zeref_study_quality import is_valid_narration, topic_from_answer


def test_accepts_simple_complete_definitions():
    assert is_valid_narration("apple", "The apple is a round fruit.")
    assert is_valid_narration("oct", "The oct is eight.")


def test_rejects_existential_clause_after_singular_copula():
    answer = "The napping is there are multiple different types."
    assert topic_from_answer(answer) == "napping"
    assert not is_valid_narration("napping", answer)


def test_rejects_clause_starters_that_break_the_definition_template():
    assert not is_valid_narration("napping", "The napping is multiple different types.")
    assert not is_valid_narration("argument", "The argument is it is a claim.")
    assert not is_valid_narration("moon", "The moon is a natural satellite")


def test_requires_the_topic_and_direct_definition_prefix():
    assert not is_valid_narration("moon", "A moon is a natural satellite.")
    assert not is_valid_narration("moon", "The sun is a star.")
