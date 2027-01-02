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

def test_recovered_archived_sense_and_fragment_regressions():
    from zeref_study_quality import usable_recovery_definition, usable_recovery_source
    fixtures = [
        ("let", "The word let means ISO 639-3 language code for Lesing-Gelimi.", "The let is iso 639-3 language code."),
        ("crys", "Crys are a Welsh heavy rock/metal band from Resolven.", "The crys is a welsh heavy rock/metal band."),
        ("petal", "The word petal means The labia ( majora ).", "The word petal refers to the labia majora."),
        ("kneaded", "The word kneaded means To treat or form as if by kneading; to beat.", "The kneaded is to treat or form as if."),
        ("sense", "A sense is a biological system used by an organism for sensation.", "The sense is a biological system used."),
        ("sunflowers", "The word sunflowers means The commonly cultivated species, Helianthus annuus.", "The sunflowers is the commonly cultivated species."),
        ("remember", "The word remember means To recall from one's memory.", "The remember is to recall from one's memory."),
    ]
    for topic, source, answer in fixtures:
        assert not usable_recovery_definition(topic, answer, source)
    assert usable_recovery_source("petal", "The word petal means a leaf-like part of a flower.")
    assert usable_recovery_source("labia", "The labia are parts of the vulva.", "What does labia mean?")
    assert usable_recovery_definition("caterpillar", "The caterpillar is the larva of a butterfly or moth.",
                                      "The word caterpillar means The larva of a butterfly or moth.")
    assert usable_recovery_definition("remember", "To remember means to recall a memory.", "The word remember means To recall from one's memory.")


def test_dictionary_recovers_common_sense_after_specialist_collision():
    import io
    import json
    from zeref_self_study import fetch_abstract
    def opener(req, timeout=None):
        if "duckduckgo" in req.full_url:
            return io.BytesIO(b"{}")
        if "wiktionary" in req.full_url:
            return io.BytesIO(json.dumps({"en":[{"partOfSpeech":"Noun","definitions":[
                {"definition":"The labia (majora)."},
                {"definition":"A leaf-like part of a flower."}
            ]}]}).encode())
        raise OSError("Unexpected lookup")
    result=fetch_abstract("What does petal mean?", opener=opener)
    assert result["source"]=="Wiktionary" and "flower" in result["abstract"]
    assert "labia" not in result["abstract"]


def test_c137_reject_wrong_definition_without_rewriting_history():
    from zeref_study_quality import usable_recovery_definition
    assert not usable_recovery_definition("becomes", 'The becomes is word "teach" in the original sentence means.', "The word becomes means begin to be ; turn into.")
    assert not usable_recovery_definition("snout", "The snout of a pig is long and projecting.", "The word snout means The long, projecting nose, mouth, and jaw of a beast.")
    assert usable_recovery_definition("snout", "The snout is the projecting nose and jaw of an animal.", "The word snout means The long, projecting nose, mouth, and jaw of a beast.")
    assert usable_recovery_definition("caterpillar", "The caterpillar is the larva of a butterfly or moth.", "The word caterpillar means The larva of a butterfly or moth; leafworm.")

def test_c138_year_truncated_teacher_pass_is_not_rehearsed():
    from zeref_study_quality import usable_recovery_definition
    source = "The word year means A period of time akin to the time taken for the Earth to undergo a full cycle of seasons."
    assert not usable_recovery_definition("year", "The year is a period of time akin.", source)
    assert usable_recovery_definition("year", "A year is the time taken for Earth to undergo a full cycle of seasons.", source)
