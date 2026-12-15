import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_qvm_receipt_bridge as B  # noqa: E402


def _entry(tick, previous, counts):
    counts_hash = B.digest(counts)
    entry = {
        "schema": "zeref-diary/v1",
        "beast_id": "bb-7f9c2a03",
        "tick": tick,
        "prev_hash": previous,
        "growth_source": {
            "kind": "rigetti-qvm-simulated",
            "simulated": True,
            "provider": "azure-quantum/rigetti",
            "target": "rigetti.sim.qvm",
            "job_id": "job-%d" % tick,
            "job_name": "zeref-diary-tick-%d-bb-7f9c2a03" % tick,
            "shots": 256,
            "counts": counts,
            "counts_sha256": counts_hash,
            "quil_sha256": "a" * 64,
        },
        "hash": "",
    }
    body = dict(entry)
    body.pop("hash")
    entry["hash"] = B.digest(body)
    return entry


def test_extracts_verified_simulated_qvm_receipt_and_features():
    counts = {"101": 128, "110": 128}
    entry = _entry(1, None, counts)
    receipt = B.extract([json.dumps(entry)])
    assert receipt["schema"] == "zeref-qvm-cns-receipt/v1"
    assert receipt["source_tick"] == 1
    assert receipt["job_id"] == "job-1"
    assert receipt["simulated"] is True
    assert receipt["physical_hardware_execution"] is False
    assert receipt["shots"] == 256
    assert receipt["quantum_spark"] == pytest.approx([1.0, 0.5, 0.5, 0.0, 1.0 / 3.0])
    assert receipt["receipt_ref"].startswith("zeref-diary:1:")


def test_verifies_full_hash_chain_before_emitting_latest_receipt():
    first = _entry(1, None, {"101": 128, "110": 128})
    second = _entry(2, first["hash"], {"100": 128, "111": 128})
    receipt = B.extract([json.dumps(first), json.dumps(second)])
    assert receipt["source_tick"] == 2
    tampered = dict(first)
    tampered["growth_source"] = {"kind": "deterministic-fallback"}
    with pytest.raises(ValueError, match="hash mismatch"):
        B.extract([json.dumps(tampered), json.dumps(second)])


def test_skips_non_qvm_and_invalid_count_receipts():
    entry = _entry(1, None, {"101": 128, "110": 128})
    entry["growth_source"]["simulated"] = False
    body = dict(entry)
    body.pop("hash")
    entry["hash"] = B.digest(body)
    assert B.extract([json.dumps(entry)]) is None

    entry = _entry(1, None, {"101": 128, "110": 128})
    entry["growth_source"]["counts"]["101"] = 127
    body = dict(entry)
    body.pop("hash")
    entry["hash"] = B.digest(body)
    assert B.extract([json.dumps(entry)]) is None


def test_rejects_broken_chain():
    first = _entry(1, None, {"101": 128, "110": 128})
    second = _entry(2, "wrong-parent", {"100": 128, "111": 128})
    with pytest.raises(ValueError, match="previous hash mismatch"):
        B.extract([json.dumps(first), json.dumps(second)])
