"""Orphan weights registry and phos_grow guard, 2026-12-21 night."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from beastbox.phos_grow_guard import (  # noqa: E402
    RATE_LIMITS, GrowthGateError, check_rate_limits,
    guarded_checkpoint_write, rollback_checkpoint,
)

ORPHANS = ROOT / "models" / "qc67" / "orphans.json"
EXPECTED = {"cosmos_born.pt", "spark_cst.pt", "phos_weights.pt",
            "cosmos-cst.gguf", "cosmos_born.meta.json", "phos_grow.py"}


def test_every_orphan_documented_explicit():
    data = json.loads(ORPHANS.read_text(encoding="utf-8"))
    assert data["hf_revision"] == "b414724c627300c41b099dcc6853766d08fd27a4"
    names = {entry["name"] for entry in data["orphans"]}
    assert names == EXPECTED
    for entry in data["orphans"]:
        assert entry["status"].startswith("ORPHAN")
        assert entry["consumer_github"].startswith("none")
        assert len(entry["sha256"]) == 64
        int(entry["sha256"], 16)
        assert entry["hash_origin"] == (
            "manifest_at_pinned_revision_drift_receipt")
        assert entry["label"] in ("CARRIED", "UNLABELLED")
    grow = [e for e in data["orphans"] if e["name"] == "phos_grow.py"][0]
    assert grow["kit_path"] == "architecture/phos_grow.py"
    assert grow["rate_limits"]["lifetime_ceiling"] is None


def test_orphans_not_in_pins():
    pins = json.loads((ROOT / "models/qc67/pins.json").read_text())
    pinned = {path.rsplit("/", 1)[-1] for path in pins["files"]}
    assert not (EXPECTED & pinned)


def test_guarded_write_backup_gate_and_rollback(tmp_path):
    ckpt = tmp_path / "phos.pt"
    ckpt.write_bytes(b"original-weights")
    receipt = guarded_checkpoint_write(
        ckpt, b"grown-weights", lambda data: 1.25, best_val_loss=1.30)
    assert ckpt.read_bytes() == b"grown-weights"
    backup = Path(receipt["backup"])
    assert backup.read_bytes() == b"original-weights"
    assert receipt["lifetime_ceiling"] is None
    rollback_checkpoint(ckpt, backup)
    assert ckpt.read_bytes() == b"original-weights"


def test_val_gate_rejects_worse_and_leaves_original(tmp_path):
    ckpt = tmp_path / "phos.pt"
    ckpt.write_bytes(b"original-weights")
    with pytest.raises(GrowthGateError):
        guarded_checkpoint_write(
            ckpt, b"worse-weights", lambda data: 2.0, best_val_loss=1.30)
    assert ckpt.read_bytes() == b"original-weights"
    with pytest.raises(GrowthGateError):
        guarded_checkpoint_write(ckpt, b"x", lambda data: False)
    assert ckpt.read_bytes() == b"original-weights"
    assert not list(tmp_path.glob("*.tmp"))


def test_birth_write_has_no_backup_but_still_gated(tmp_path):
    ckpt = tmp_path / "new.pt"
    receipt = guarded_checkpoint_write(ckpt, b"born", lambda data: True)
    assert receipt["backup"] is None
    assert ckpt.read_bytes() == b"born"


def test_rate_limits_kept_lifetime_ceiling_null():
    ok = check_rate_limits(burst_steps=400, new_chars=2000, poll_s=900)
    assert ok["within_rate_limits"] is True
    assert ok["lifetime_ceiling"] is None
    assert RATE_LIMITS["lifetime_ceiling"] is None
    with pytest.raises(GrowthGateError):
        check_rate_limits(burst_steps=401, new_chars=0, poll_s=900)
    with pytest.raises(GrowthGateError):
        check_rate_limits(burst_steps=1, new_chars=0, poll_s=60)
