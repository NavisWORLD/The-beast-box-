"""Receipts must describe actual weight changes and preserve append-only state."""
import copy
import hashlib
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import zeref_appetite_loop as A

EVENT = {"event_id": "fixture", "question": "What is a fort?",
         "narration": "A fort is a strong place that keeps people safe.",
         "source": "https://en.wikipedia.org/wiki/Fortification",
         "license": "CC-BY-SA-4.0", "topic": "fort"}


def test_attempt_scope_hash_and_duplicate():
    before = A.initial_state()
    record, after = A.run_cycle(before, study_event=EVENT)
    hebb = record["hebbian"]
    assert hebb["attempted"] and hebb["applied"]
    assert hebb["weights_sha256_before"] == A._sha256_obj(before["weights"])
    assert hebb["weights_sha256"] == A._sha256_obj(after["weights"])
    assert hebb["weight_scope"] == "carried_lived_12x12"
    assert hebb["pinned_serving_write"] is False
    assert record["spark"]["weight_write"] is False
    replay, retained = A.run_cycle(after, study_event=EVENT)
    assert replay["hebbian"]["attempted"] is False
    assert replay["hebbian"]["zero_reason"] == "already_consumed_study_event"
    assert retained["weights"] == after["weights"]
    assert retained["ledger"][:-1] == after["ledger"]


def test_wrong_delta_fails_closed():
    before = A.initial_state()
    copy_before = copy.deepcopy(before)
    real = A.hebbian_step
    def false_receipt(*args, **kwargs):
        result = real(*args, **kwargs)
        result["hebbian_receipt"]["applied_delta_norm"] *= 2.0
        return result
    with patch.object(A, "hebbian_step", side_effect=false_receipt):
        with pytest.raises(ValueError, match="actual matrix delta"):
            A.run_cycle(before, study_event=EVENT)
    assert before == copy_before


def test_archive_draw_stage_cannot_claim_weight_input(tmp_path, monkeypatch):
    data = bytes(range(16))
    table = tmp_path / "dice.bin"
    table.write_bytes(data)
    monkeypatch.setattr(A, "TABLE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(A, "TOTAL_SHOTS", len(data)*8)
    before = A.initial_state()
    r, s = A.run_cycle(before, study_event=EVENT, dice_table=table)
    zero, z = A.run_cycle(before, study_event=EVENT)
    assert r["spark"]["drawn"] is True
    assert r["spark"]["weight_input"] is False
    assert r["hebbian"]["recorded_archive_weight_input"] is False
    assert zero["spark"]["drawn"] is False
    assert s["weights"] == z["weights"]
    assert r["hebbian"] == zero["hebbian"]


def test_audit_replays_and_rejects_altered_persisted_matrix(tmp_path, monkeypatch):
    import zeref_appetite_audit as audit
    data = bytes(range(16))
    table = tmp_path / "dice.bin"
    table.write_bytes(data)
    monkeypatch.setattr(A, "TABLE_SHA256", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(A, "TOTAL_SHOTS", len(data)*8)
    before = A.initial_state()
    _, after = A.run_cycle(before, study_event=EVENT, dice_table=table)
    _, latest = A.run_cycle(after)
    result = audit.audit(before, after, EVENT, latest, table)
    assert result["retained_exact_at_latest"] is True
    assert result["duplicate_update_applied"] is False
    assert set(row["weights_sha256"] for row in
               result["current_archive_path"].values()) == {
                    result["after_weights_sha256"]}
    assert result["pinned_write"] is False
    bad = copy.deepcopy(after)
    bad["weights"][0][0] += 0.1
    with pytest.raises(ValueError, match="persisted weight receipt mismatch"):
        audit.audit(before, bad, EVENT, latest, table)
