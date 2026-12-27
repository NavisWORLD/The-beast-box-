import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_select_study_event as selector


def make_entry(status="studied", label="TAUGHT", source_url="https://en.wikipedia.org/wiki/Nap", license_name="CC-BY-SA-4.0"):
    question = "What is the napping?"
    answer = "The napping is a short period of sleep."
    row = {
        "assistant": answer,
        "label": label,
        "license": license_name,
        "mode": "chat",
        "origin": source_url,
        "source": "zeref-self-study-taught",
        "user": question,
    }
    entry = {
        "schema": "zeref-self-study-ledger/v1",
        "status": status,
        "question": question,
        "topic": "napping",
        "source_url": source_url,
        "source": "Wikidata" if license_name == "CC0-1.0" else "Wikipedia",
        "license": license_name,
        "taught_row": row,
        "confusion_before": 0.8,
        "prev": "genesis",
    }
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode("utf-8")).hexdigest()
    entry["id"] = entry["hash"][:16]
    return entry


def test_selects_complete_verified_taught_event():
    entry = make_entry()
    verified = selector.verified_entries([json.dumps(entry)])
    event = selector.select_event(verified)
    assert event is not None
    assert event["event_id"] == entry["hash"]
    assert event["topic"] == "napping"


def test_failed_or_non_taught_rows_are_never_selected():
    failed = make_entry(status="narration_failed")
    wrong_label = make_entry(label="DRAFT")
    assert selector.select_event([failed, wrong_label]) is None


def test_untrusted_source_host_is_never_selected():
    entry = make_entry(source_url="https://example.com/wiki/Nap")
    assert selector.select_event([entry]) is None


def test_tampered_ledger_fails_closed():
    entry = make_entry()
    entry["taught_row"]["assistant"] = "Changed after hashing."
    try:
        selector.verified_entries([json.dumps(entry)])
    except ValueError:
        pass
    else:
        raise AssertionError("tampered ledger was accepted")


def test_selects_verified_cc0_wikidata_event():
    entry = make_entry(
        source_url="https://www.wikidata.org/wiki/Q123",
        license_name="CC0-1.0",
    )
    verified = selector.verified_entries([json.dumps(entry)])
    event = selector.select_event(verified)
    assert event is not None
    assert event["source"] == "https://www.wikidata.org/wiki/Q123"
    assert event["license"] == "CC0-1.0"


def test_cc0_license_cannot_be_paired_with_untrusted_host():
    entry = make_entry(
        source_url="https://example.com/wiki/Q123",
        license_name="CC0-1.0",
    )
    assert selector.select_event([entry]) is None


def test_source_label_must_match_the_license_domain():
    entry = make_entry(
        source_url="https://www.wikidata.org/wiki/Q123",
        license_name="CC0-1.0",
    )
    entry["source"] = "Wikipedia"
    entry.pop("hash", None)
    entry["hash"] = hashlib.sha256(
        selector.canonical(entry).encode("utf-8")
    ).hexdigest()
    assert selector.select_event([entry]) is None


def make_native_entry(topic="Banach space", answer=None, review_passed=True):
    if answer is None:
        answer = (
            "Banach space is a mathematical setting where distances come from a norm "
            "and convergent behavior stays inside the space."
        )
    question = "What is a " + topic + "?"
    source_excerpt = (
        "A Banach space is a complete normed vector space. "
        "Every Cauchy sequence converges to a limit in the space."
    )
    provenance = {
        "narrator": "pinned-rawrphos",
        "teacher_model": "smollm2:360m",
        "teacher_reply": "PASS\\nThe explanation is supported by the source.",
        "teacher_review_passed": review_passed,
        "checkpoint_step": 50864,
        "checkpoint_sha256": "a" * 64,
        "release_tag": "zeref-006-cycle-102-8eec342bd24d",
        "release_asset_sha256": "b" * 64,
        "release_asset_verified": True,
        "source_excerpt": source_excerpt,
        "seed": 123,
        "run_id": "test-run",
        "edited": False,
    }
    row = {
        "assistant": answer,
        "label": "TAUGHT",
        "license": "CC-BY-SA-4.0",
        "mode": "chat",
        "origin": "https://en.wikipedia.org/wiki/Banach_space",
        "source": "zeref-self-study-taught",
        "user": question,
        "narrator": "pinned-rawrphos",
        "narration_provenance": provenance,
    }
    entry = {
        "schema": "zeref-self-study-ledger/v1",
        "status": "studied",
        "question": question,
        "topic": topic,
        "source_url": row["origin"],
        "source": "Wikipedia",
        "license": "CC-BY-SA-4.0",
        "taught_row": row,
        "narration_provenance": provenance,
        "confusion_before": 0.8,
        "prev": "genesis",
    }
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode("utf-8")).hexdigest()
    entry["id"] = entry["hash"][:16]
    return entry


def test_native_zeref_narration_requires_verified_pin_and_teacher_pass():
    entry = make_native_entry()
    assert selector.select_event([entry]) is not None
    rejected = make_native_entry(review_passed=False)
    assert selector.select_event([rejected]) is None


def test_native_zeref_narration_rejects_ambiguous_bare_banach_and_bound():
    banach = make_native_entry(topic="Banach", answer="Banach is a Polish language surname with several historical uses.")
    bound = make_native_entry(topic="bound", answer="Bound describes a limit or constraint within a mathematical problem.")
    assert selector.select_event([banach]) is None
    assert selector.select_event([bound]) is None


def test_native_zeref_narration_rejects_missing_checkpoint_or_asset_proof():
    entry = make_native_entry()
    entry["narration_provenance"]["release_asset_verified"] = False
    entry["taught_row"]["narration_provenance"] = entry["narration_provenance"]
    entry.pop("hash")
    entry.pop("id")
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode("utf-8")).hexdigest()
    entry["id"] = entry["hash"][:16]
    assert selector.select_event([entry]) is None


def test_selected_event_carries_novelty_receipt():
    entry = make_entry()
    entry["novelty"] = {"schema": "zeref-novelty/v1", "novelty": 0.75,
                        "coverage_gap": 1.0, "familiarity": 0.333333}
    entry.pop("hash")
    entry.pop("id")
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode("utf-8")).hexdigest()
    entry["id"] = entry["hash"][:16]
    event = selector.select_event([entry])
    assert event is not None
    assert event["novelty"]["novelty"] == 0.75


def test_teacher_recovery_event_requires_label_and_pass():
    entry = make_entry(
        source_url="https://en.wiktionary.org/wiki/caterpillar",
        license_name="CC-BY-SA-4.0",
    )
    answer = "The caterpillar is the larva of a butterfly or moth."
    provenance = {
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
    }
    entry.update({
        "question": "What does caterpillar mean?",
        "topic": "caterpillar",
        "source": "Wiktionary",
    })
    entry["taught_row"].update({
        "user": entry["question"],
        "assistant": answer,
        "origin": entry["source_url"],
        "narrator": "teacher-recovery",
        "speaker_label": "TEACHER_NOT_BEAST_VOICE",
        "narration_provenance": provenance,
    })
    entry["narration_provenance"] = provenance
    entry.pop("hash"); entry.pop("id")
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode()).hexdigest()
    entry["id"] = entry["hash"][:16]
    event = selector.select_event([entry])
    assert event is not None
    assert event["narrator"] == "teacher-recovery"
    assert event["speaker_label"] == "TEACHER_NOT_BEAST_VOICE"
    assert event["teacher_review"] == "PASS\nSupported."
    assert event["teacher_model_review_passed"] is True
    # Rehash the contradictory row and ledger to prove integrity alone
    # cannot make a literal FAIL eligible for Hebbian plasticity.
    provenance["teacher_review"] = "FAIL"
    provenance["recovery"]["teacher_model_review_passed"] = False
    entry.pop("hash"); entry.pop("id")
    entry["hash"] = hashlib.sha256(selector.canonical(entry).encode()).hexdigest()
    entry["id"] = entry["hash"][:16]
    assert selector.select_event([entry]) is None
