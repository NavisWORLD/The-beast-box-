import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_onyxx_layer as O


COUNTS = {
    "000": 20, "001": 30, "010": 40, "011": 10,
    "101": 60, "110": 60, "111": 36,
}


def _latest(status="ok", at=1000.0, tick=17):
    return {
        "schema": "zeref-spark-latest/v1",
        "beast_id": "bb-deada969",
        "tick": tick,
        "at_epoch": at,
        "status": status,
        "simulated": True,
        "label": "Rigetti SIMULATED (Azure Quantum rigetti.sim.qvm, not a QPU)",
        "target": "rigetti.sim.qvm",
        "job_id": "qvm-job-17",
        "shots": 256,
        "counts": COUNTS,
        "counts_sha256": hashlib.sha256(
            json.dumps(COUNTS, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest(),
        "consecutive_failures": 0 if status == "ok" else 4,
        "last_ok": {
            "tick": tick,
            "at_epoch": at,
            "job_id": "qvm-job-17",
            "shots": 256,
            "counts": COUNTS,
            "counts_sha256": hashlib.sha256(
                json.dumps(COUNTS, sort_keys=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest(),
        },
    }


def test_resolve_fresh_rigetti_tick_into_bounded_54d(monkeypatch):
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: _latest())
    live, receipt = O.resolve_rigetti_spark_live(now=1030.0)
    assert live is not None
    assert live["t"] == 17
    assert len(live["N"]) == 54
    assert all(-1.0 <= value <= 1.0 for value in live["N"])
    assert receipt["state"] == "fresh"
    assert receipt["source_class"] == "simulator"
    assert receipt["simulated"] is True
    assert receipt["routing_receipt_sha256"]
    assert receipt["dimensions"] == 54


def test_resolve_rejects_stale_or_failed_rigetti_ticks(monkeypatch):
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: _latest(at=1000.0))
    live, receipt = O.resolve_rigetti_spark_live(now=1200.0)
    assert live is None and receipt["state"] == "stale"

    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: _latest(status="failed", at=1190.0))
    live, receipt = O.resolve_rigetti_spark_live(now=1200.0)
    assert live is None and receipt["state"] == "failed"


def test_onyxx_passes_fresh_rigetti_54d_into_existing_spark_bridge(monkeypatch):
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: _latest(at=1000.0))
    monkeypatch.setattr(O.time, "time", lambda: 1030.0)
    state = O.initial_state()
    record, new_state = O.run_onyxx_cycle(state, spark_live=True)
    assert record["appetite"]["spark_live"] is not None
    assert record["spark_live_provenance"]["state"] == "fresh"
    assert record["spark_live_provenance"]["source_class"] == "simulator"
    assert new_state["spark_state"]["step"] == 17
    assert 0.0 <= record["appetite"]["spark_live"]["condition54_max_abs"] <= 1.0
    assert record["appetite"]["spark_live"]["condition54_rms"] >= 0.0



def test_resolve_rejects_latest_last_good_provenance_mismatch(monkeypatch):
    latest = _latest()
    latest["last_ok"]["job_id"] = "different-job"
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: latest)
    live, receipt = O.resolve_rigetti_spark_live(now=1030.0)
    assert live is None
    assert receipt["state"] == "invalid"
    assert "job_id" in receipt["reason"]


def test_resolve_rejects_count_hash_mismatch_and_local_sim_target(monkeypatch):
    bad_hash = _latest()
    bad_hash["last_ok"]["counts_sha256"] = "0" * 64
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: bad_hash)
    live, receipt = O.resolve_rigetti_spark_live(now=1030.0)
    assert live is None and receipt["state"] == "invalid"

    local = _latest()
    local["target"] = "local-sim"
    monkeypatch.setattr(O, "_fetch_spark_latest", lambda: local)
    live, receipt = O.resolve_rigetti_spark_live(now=1030.0)
    assert live is None and receipt["state"] == "invalid"


def test_onyxx_workflow_runs_after_relevant_main_changes_on_blacksmith():
    workflow = (ROOT / ".github/workflows/zeref-onyxx-layer.yml").read_text(encoding="utf-8")
    assert 'branches: [main]' in workflow
    assert '"scripts/zeref_onyxx_layer.py"' in workflow
    assert '"beastbox/spark_feed.py"' in workflow
    assert "runs-on: blacksmith-4vcpu-ubuntu-2404" in workflow
