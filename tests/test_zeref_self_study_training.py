import json

from scripts.zeref_self_study_training import load_approved_rows, validate_self_study_row


VALID = {
    "user": "What is the academy?",
    "assistant": "The academy is an institution of tertiary education.",
    "label": "TAUGHT",
    "license": "CC-BY-SA-4.0",
    "origin": "https://en.wikipedia.org/wiki/Academy",
    "source": "zeref-self-study-taught",
}


def test_accepts_attributed_well_formed_taught_definition():
    assert validate_self_study_row(VALID)


def test_rejects_unattributed_or_unlicensed_rows():
    for key, value in (("origin", "http://example.org/a"),
                       ("origin", ""),
                       ("license", ""),
                       ("license", "unknown-license")):
        row = dict(VALID)
        row[key] = value
        assert not validate_self_study_row(row)


def test_rejects_non_taught_and_malformed_narration():
    row = dict(VALID, label="SEARCHED")
    assert not validate_self_study_row(row)
    row = dict(VALID, assistant="The academy is there are several things.")
    assert not validate_self_study_row(row)


def test_loads_only_valid_unique_rows_from_growing_corpus(tmp_path):
    path = tmp_path / "evidence/zeref-growing-self-study"
    path.mkdir(parents=True)
    rows = [VALID, VALID, dict(VALID, label="SEARCHED")]
    (path / "dialogue.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    loaded = load_approved_rows(tmp_path)
    assert loaded == [VALID]
