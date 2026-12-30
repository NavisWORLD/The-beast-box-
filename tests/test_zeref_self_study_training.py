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


def test_parameter_delta_summary_measures_real_parameter_changes():
    import torch
    from scripts.zeref_growing import parameter_delta_summary

    model = torch.nn.Sequential(torch.nn.Linear(2, 1, bias=False))
    with torch.no_grad():
        model[0].weight.zero_()
    before = {name: value.detach().clone() for name, value in model.named_parameters()}
    with torch.no_grad():
        model[0].weight.add_(torch.tensor([[3.0, 4.0]], dtype=model[0].weight.dtype))
    result = parameter_delta_summary(before, model)
    assert abs(result["weight_delta_l2"] - 5.0) < 1e-6
    assert abs(result["weight_delta_max_abs"] - 4.0) < 1e-6
    assert result["changed_parameters"] == 2
    assert result["changed_tensors"] == 1


def test_parameter_delta_summary_reports_zero_after_restore():
    import torch
    from scripts.zeref_growing import parameter_delta_summary

    model = torch.nn.Sequential(torch.nn.Linear(2, 1, bias=False))
    before = {name: value.detach().clone() for name, value in model.named_parameters()}
    result = parameter_delta_summary(before, model)
    assert result["weight_delta_l2"] == 0.0
    assert result["changed_parameters"] == 0


def test_self_study_examples_are_injected_on_a_deterministic_rotation():
    from scripts.zeref_self_study_training import ensure_self_study_in_batch

    study_a = {"kind": "self-study", "row_sha256": "a"}
    study_b = {"kind": "self-study", "row_sha256": "b"}
    batch = [{"kind": "reading"} for _ in range(8)]
    ensure_self_study_in_batch(batch, [study_a, study_b], step=2, reading=True)
    assert batch[0] == study_a
    batch = [{"kind": "reading"} for _ in range(8)]
    ensure_self_study_in_batch(batch, [study_a, study_b], step=34, reading=True)
    assert batch[0] == study_b
    batch = [{"kind": "reading"} for _ in range(8)]
    ensure_self_study_in_batch(batch, [study_a, study_b], step=3, reading=True)
    assert batch[0]["kind"] == "reading"


def test_accepts_attributed_native_zeref_narration():
    row = {
        "user": "What does moon mean?",
        "assistant": "The moon circles Earth and reflects sunlight, so we can see it at night.",
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
        "origin": "https://en.wikipedia.org/wiki/Moon",
        "source": "zeref-self-study-taught",
        "narrator": "pinned-rawrphos",
        "narration_provenance": {
            "checkpoint_step": 50864,
            "checkpoint_sha256": "a" * 64,
            "release_asset_verified": True,
            "teacher_model": "smollm2:360m",
            "teacher_review_passed": True,
            "teacher_reply": "The moon is a natural satellite.",
            "teacher_review": "PASS\\nThe explanation is supported.",
            "source_excerpt": "The Moon is Earth's only natural satellite. It reflects sunlight at night.",
        },
    }
    assert validate_self_study_row(row)


def test_rejects_native_rows_without_an_explicit_teacher_pass():
    row = {
        "user": "What does moon mean?",
        "assistant": "The moon circles Earth and reflects sunlight, so we can see it at night.",
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
        "origin": "https://en.wikipedia.org/wiki/Moon",
        "source": "zeref-self-study-taught",
        "narrator": "pinned-rawrphos",
        "narration_provenance": {
            "checkpoint_step": 50864,
            "checkpoint_sha256": "a" * 64,
            "release_asset_verified": True,
            "teacher_model": "smollm2:360m",
            "teacher_review_passed": False,
            "teacher_reply": "The moon is a natural satellite.",
            "teacher_review": "FAIL\\nThe explanation is not supported.",
            "source_excerpt": "The Moon is Earth's only natural satellite. It reflects sunlight at night.",
        },
    }
    assert not validate_self_study_row(row)


def test_accepts_labelled_teacher_recovery_and_rejects_unlabelled():
    import hashlib
    answer = "The caterpillar is the larva of a butterfly or moth."
    row = {
        "user": "What does caterpillar mean?",
        "assistant": answer,
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
        "origin": "https://en.wiktionary.org/wiki/caterpillar",
        "source": "zeref-self-study-taught",
        "narrator": "teacher-recovery",
        "speaker_label": "TEACHER_NOT_BEAST_VOICE",
        "narration_provenance": {
            "narrator": "teacher-recovery",
            "speaker_label": "TEACHER_NOT_BEAST_VOICE",
            "teacher_model": "smollm2:360m",
            "teacher_reply": "Caterpillar: The larva of a butterfly or moth, feeding on leaves.",
            "teacher_review": "PASS\nSupported.",
            "teacher_review_passed": True,
            "source_excerpt": "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
            "narration_attempts": [{"attempt": 1, "reply": " It's a flower."}],
            "recovery": {
                "speaker_label": "TEACHER_NOT_BEAST_VOICE",
                "candidate": answer,
                "candidate_sha256": hashlib.sha256(answer.encode()).hexdigest(),
                "candidate_admitted": True,
            },
        },
    }
    assert validate_self_study_row(row)
    unlabelled = dict(row)
    unlabelled.pop("speaker_label")
    assert not validate_self_study_row(unlabelled)
    from copy import deepcopy
    false_pass = deepcopy(row)
    false_pass["narration_provenance"]["teacher_review"] = "FAIL\nNot supported."
    false_pass["narration_provenance"]["recovery"].update({
        "teacher_model_review_passed": False, "deterministic_entailment_passed": True,
        "review_basis": "deterministic-source-entailment", "teacher_review_passed": True,
    })
    assert not validate_self_study_row(false_pass)
    contradicts = deepcopy(row)
    contradicts["narration_provenance"]["recovery"]["teacher_review"] = "FAIL"
    assert not validate_self_study_row(contradicts)
    missing_literal = deepcopy(row)
    missing_literal["narration_provenance"]["teacher_review"] = "PASS: maybe"
    assert not validate_self_study_row(missing_literal)


def test_teacher_pass_does_not_force_wrong_archived_sense_into_optimizer():
    import hashlib
    def row(topic, answer, excerpt):
        return dict(user=f"What does {topic} mean?", assistant=answer, label="TAUGHT",
                    license="CC-BY-SA-4.0", origin=f"https://en.wiktionary.org/wiki/{topic}",
                    source="zeref-self-study-taught", narrator="teacher-recovery",
                    speaker_label="TEACHER_NOT_BEAST_VOICE", narration_provenance={
                        "narrator":"teacher-recovery", "speaker_label":"TEACHER_NOT_BEAST_VOICE",
                        "teacher_model":"smollm2:360m", "teacher_reply":answer,
                        "teacher_review":"PASS\nSupported.", "teacher_review_passed":True,
                        "source_excerpt":excerpt, "narration_attempts":[],
                        "recovery":{"speaker_label":"TEACHER_NOT_BEAST_VOICE","candidate":answer,
                                    "candidate_sha256":hashlib.sha256(answer.encode()).hexdigest(),
                                    "candidate_admitted":True}})
    assert not validate_self_study_row(row(
        "petal", "The word petal refers to the labia majora.",
        "The word petal means The labia ( majora )."))
    assert not validate_self_study_row(row(
        "let", "The let is ISO 639-3 language code.",
        "The word let means ISO 639-3 language code for Lesing-Gelimi."))
    assert validate_self_study_row(row(
        "petal", "A petal is a leaf-like part of a flower.",
        "The word petal means a leaf-like part of a flower."))
