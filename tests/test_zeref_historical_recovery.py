"""Historical recovery is a linked, exactly-once teacher path, not rewritten speech."""
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import zeref_self_study as S


def _old(topic="caterpillar", entries=()):
    question = f"What does {topic} mean?"
    if topic == "spain":
        abstract = "Spain is a country in Europe that controls much of the Iberian Peninsula and nearby islands."
        teacher = abstract
        url = "https://simple.wikipedia.org/wiki/Spain"
        source = "Simple English Wikipedia"
    else:
        abstract = "The word caterpillar means The larva of a butterfly or moth ; leafworm."
        teacher = "Caterpillar: The larva of a butterfly or moth, feeding on leaves."
        url = "https://en.wiktionary.org/wiki/caterpillar"
        source = "Wiktionary"
    provenance = {
        "narrator": "pinned-rawrphos", "teacher_model": "smollm2:360m",
        "teacher_reply": teacher, "source_excerpt": abstract,
        "release_asset_verified": True, "teacher_review_passed": False,
        "narration_attempts": [{"reply": " It's a flower."}], "run_id": "old-run",
    }
    return S.build_entry(list(entries), datetime(2026, 12, 26, tzinfo=timezone.utc),
                         {"topic": topic, "question": question, "search_query": question},
                         {"url": url, "source": source, "license": "CC-BY-SA-4.0"},
                         None, "narration_failed", " It's a flower.", provenance)


def _screen(tmp_path, heldout=("unrelated oracle",)):
    full = tmp_path / "evidence/zeref-self-study"
    full.mkdir(parents=True, exist_ok=True)
    hashes = [hashlib.sha256(text.encode()).hexdigest() for text in heldout]
    (full / "heldout-hashes.json").write_text(json.dumps({
        "hashes": hashes, "oracle_sha256": "a" * 64, "oracle_unique_normalized": len(hashes),
    }))
    path = tmp_path / "screen.json"
    path.write_text(json.dumps({"rows": [{"p": "a" * 16, "a": "b" * 16}]}))
    return S.Screen(tmp_path, path)


def test_historical_recovery_appends_exact_parent_without_rewriting_and_dedupes(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    old = _old()
    monkeypatch.setattr(S, "_HISTORICAL_RECOVERY_FIRST", old["id"])
    original = json.dumps(old, sort_keys=True)
    screen = _screen(tmp_path)
    errors = []
    def review(prompt):
        assert "The caterpillar is the larva of a butterfly or moth." in prompt
        errors.append(prompt)
        return "PASS\nSupported by source."
    recovered = S.recover_historical_study([old], [], [], screen,
                                          datetime.now(timezone.utc), reviewer=review)
    assert recovered is not None
    entry, row = recovered["entry"], recovered["row"]
    assert row["assistant"] == "The caterpillar is the larva of a butterfly or moth."
    assert entry["zeref_narration"] == old["zeref_narration"]
    assert row["speaker_label"] == "TEACHER_NOT_BEAST_VOICE"
    assert row["narration_provenance"]["recovery"]["parent_ledger_sha256"] == old["hash"]
    assert entry["confusion_after"] == "unmeasured"
    assert json.dumps(old, sort_keys=True) == original
    assert S.verify_ledger([old, entry]) == (True, 2)
    assert S.recover_historical_study([old, entry], [row], [], screen,
                                      datetime.now(timezone.utc), reviewer=review) is None
    assert len(errors) == 1


def test_historical_recovery_rejects_heldout_and_records_failed_teacher_review(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    old = _old()
    screen = _screen(tmp_path, ("what does caterpillar mean",))
    assert S.recover_historical_study([old], [], [], screen, datetime.now(timezone.utc),
                                      reviewer=lambda _: (_ for _ in ()).throw(AssertionError("must not review heldout"))) is None
    screen = _screen(tmp_path)
    calls = []
    def reject(prompt):
        calls.append(prompt)
        assert "Teacher notes:" not in prompt
        assert old["narration_provenance"]["source_excerpt"] in prompt
        assert "Definition: The caterpillar is the larva of a butterfly or moth." in prompt
        return "FAIL\nNot supported."
    recovered = S.recover_historical_study([old], [], [], screen, datetime.now(timezone.utc), reviewer=reject)
    assert len(calls) == 1
    assert recovered["row"] is None
    entry = recovered["entry"]
    assert entry["status"] == "historical_recovery_failed"
    recovery = entry["narration_provenance"]["recovery"]
    assert recovery["teacher_review"] == "FAIL\nNot supported."
    assert recovery["teacher_model_review_passed"] is False
    assert recovery["deterministic_entailment_passed"] is True
    assert recovery["review_basis"] == "rejected"
    assert recovery["teacher_review_passed"] is False
    assert recovery["candidate_admitted"] is False
    assert recovery["review_prompt_version"] == "source-definition-entailment/v2"
    assert recovery["review_prompt_sha256"] == hashlib.sha256(calls[0].encode()).hexdigest()
    assert S.verify_ledger([old, entry]) == (True, 2)
    assert S.recover_historical_study([old, entry], [], [], screen, datetime.now(timezone.utc), reviewer=reject) is None
    assert len(calls) == 1


def test_spain_gets_fresh_paraphrase_without_copy_screen_relaxation(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    old = _old("spain")
    screen = _screen(tmp_path)
    monkeypatch.setattr(S, "_smollm_teacher",
                        lambda *args, **kwargs: "Spain is a European country on the Iberian Peninsula.")
    recovered = S.recover_historical_study([old], [], [], screen, datetime.now(timezone.utc),
                                          reviewer=lambda _: "PASS\nSupported.")
    assert recovered is not None
    assert recovered["row"]["assistant"] == "Spain is a European country on the Iberian Peninsula."
    assert S._verbatim_run(recovered["row"]["assistant"], old["narration_provenance"]["source_excerpt"]) is None


def test_run_uses_existing_writer_and_preserves_full_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    monkeypatch.setattr(S, "_smollm_teacher", lambda *args, **kwargs: "PASS\nSupported.")
    old = _old()
    _screen(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    lessons = tmp_path / "lessons.jsonl"
    ledger.write_text(S._canonical(old) + "\n")
    lessons.write_text("")
    receipt = S.run(ledger, rows, [], lessons, tmp_path / "screen.json",
                    now=datetime(2026, 12, 27, tzinfo=timezone.utc),
                    forced_topic="caterpillar", recover_history=True)
    assert receipt["events"] == 1
    assert receipt["parent_ledger_sha256"] == old["hash"]
    assert receipt["study_trigger"] == "historical_teacher_recovery"
    entries = S._load_jsonl(ledger)
    assert entries[0] == old
    assert S.verify_ledger(entries) == (True, 2)
    assert len(S._load_jsonl(rows)) == 1
    assert entries[1]["hash"] == receipt["new_ledger_sha256"]


def test_failed_teacher_review_keeps_extractive_candidate_once_in_run(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    calls = []
    def reject(*args, **kwargs):
        calls.append(args[0])
        return "FAIL"
    monkeypatch.setattr(S, "_smollm_teacher", reject)
    old = _old()
    _screen(tmp_path)
    ledger = tmp_path / "ledger.jsonl"
    rows = tmp_path / "rows.jsonl"
    lessons = tmp_path / "lessons.jsonl"
    ledger.write_text(S._canonical(old) + "\n")
    lessons.write_text("")
    receipt = S.run(ledger, rows, [], lessons, tmp_path / "screen.json",
                    now=datetime(2026, 12, 27, tzinfo=timezone.utc),
                    forced_topic="caterpillar", recover_history=True)
    assert receipt["status"] == "historical_recovery_failed"
    assert receipt["events"] == 0
    assert receipt["teacher_review"] == "FAIL"
    assert receipt["teacher_review_passed"] is False
    assert len(calls) == 1
    assert not rows.exists()
    entries = S._load_jsonl(ledger)
    assert entries[0] == old
    assert S.verify_ledger(entries) == (True, 2)


def test_live_narration_recovery_uses_same_prompt_and_records_explicit_fail(monkeypatch):
    import types
    from unittest.mock import patch
    fake = types.ModuleType("zeref_talk_github")
    fake.load_pin = lambda: {}
    fake.verify_and_extract = lambda asset, pin, dest: dest
    def fake_talk(checkpoint, pin, history, prompt, identity, seed=0, **kwargs):
        return {"zeref": " Here is when the other.", "step": 56624,
                "checkpoint_sha256": "a" * 64,
                "release_tag": "zeref-006-cycle-120-430222b06b82",
                "release_asset_sha256": "b" * 64,
                "release_asset_verified": True, "decoding": {"seed": seed},
                "prompt_sha256": "c" * 64, "generated_tokens": 8,
                "seconds": 0.1, "edited": False}
    fake.talk = fake_talk
    calls = []
    def teacher(prompt, *args, **kwargs):
        calls.append(prompt)
        if len(calls) == 1:
            return "Caterpillar: The larva of a butterfly or moth, feeding on leaves."
        assert prompt == S.recovery_review_prompt(
            "caterpillar",
            "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
            "The caterpillar is the larva of a butterfly or moth.")
        return "FAIL"
    monkeypatch.setattr(S, "_smollm_teacher", teacher)
    with patch.dict(sys.modules, {"zeref_talk_github": fake}):
        out = S.narrate_with_pinned_zeref(
            "caterpillar",
            "The word caterpillar means The larva of a butterfly or moth ; leafworm.",
            "What does caterpillar mean?", Path("asset.tar.gz"))
    assert len(calls) == 2  # initial tutoring request, one explicit FAIL review
    assert out["text"] == " Here is when the other."
    assert out["zeref_attempt_text"] == " Here is when the other."
    assert out["narrator"] == "pinned-rawrphos"
    assert out["recovery"]["speaker_label"] == "TEACHER_NOT_BEAST_VOICE"
    assert out["recovery"]["candidate_admitted"] is False
    assert out["recovery"]["teacher_review_passed"] is False
    assert out["recovery"]["teacher_model_review_passed"] is False
    assert out["recovery"]["deterministic_entailment_passed"] is True
    assert out["recovery"]["teacher_review"] == "FAIL"
    assert out["recovery"]["teacher_review_attempts"] == 1
    assert out["recovery"]["review_prompt_version"] == "source-definition-entailment/v2"
    assert len(out["narration_attempts"]) == 12
