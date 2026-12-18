import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_study_quality import is_valid_narration, topic_from_answer


def test_accepts_simple_complete_definitions():
    assert is_valid_narration("apple", "The apple is a round fruit.")
    assert is_valid_narration("oct", "The oct is eight.")
    assert is_valid_narration("self-study", "The self-study is a guided learning process.")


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


def test_rejects_ambiguous_bare_ordinal_topics():
    assert not is_valid_narration("42d", "The 42d is 42nd is the ordinal form.")
    assert not is_valid_narration("42nd", "The 42nd is an ordinal number.")
    assert is_valid_narration("42d state", "The 42d state is a bounded software state vector.")


def test_rejects_ambiguous_bound_and_banach_rows_in_both_narration_paths():
    from zeref_study_quality import is_ambiguous_topic, is_valid_zeref_narration

    assert is_ambiguous_topic("bound")
    assert is_ambiguous_topic("Banach")
    assert not is_valid_narration("bound", "The bound is a 1996 film directed.")
    assert not is_valid_narration("Banach", "The Banach is a Polish-language surname.")
    assert not is_valid_zeref_narration(
        "bound", "The bound is a 1996 film directed and released in theaters."
    )
    assert not is_valid_zeref_narration(
        "Banach", "Banach is a Polish-language surname used by many families."
    )
    assert not is_ambiguous_topic("Banach space")
    assert is_valid_narration(
        "Banach space", "The Banach space is a complete normed vector space."
    )


def test_native_zeref_narration_preserves_natural_wording():
    from zeref_study_quality import is_valid_zeref_narration, topic_from_prompt

    prompt = "What does moon mean?"
    answer = "The moon circles Earth and reflects sunlight, so we can see it at night."
    assert topic_from_prompt(prompt) == "moon"
    assert is_valid_zeref_narration("moon", answer)


def test_native_zeref_narration_rejects_source_copy_and_unsafe_text():
    from zeref_study_quality import is_valid_zeref_narration

    source = "The moon is Earth's only natural satellite and it orbits our planet every month."
    copied = "The moon is Earth's only natural satellite and it orbits our planet."
    assert not is_valid_zeref_narration("moon", copied, source)
    assert not is_valid_zeref_narration("moon", "The moon is here https://example.com.")
    assert not is_valid_zeref_narration("moon", "The moon is a natural satellite")
