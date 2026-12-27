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


def test_historical_recovery_rejects_heldout_or_failed_review(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "ROOT", tmp_path)
    old = _old()
    screen = _screen(tmp_path, ("what does caterpillar mean",))
    assert S.recover_historical_study([old], [], [], screen, datetime.now(timezone.utc),
                                      reviewer=lambda _: (_ for _ in ()).throw(AssertionError("must not review heldout"))) is None
    screen = _screen(tmp_path)
    assert S.recover_historical_study([old], [], [], screen, datetime.now(timezone.utc),
                                      reviewer=lambda _: "FAIL\nNot supported.") is None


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
