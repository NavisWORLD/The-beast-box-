"""Contract tests for the free-lane birth replug.

The births must stay plugged into recorded receipts, the live Pages
pin, Onyxx spark_signal, and the honest growing door. No test here
fires a QPU job, pays a host, or invents a reply.
"""
import importlib.util
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location(
    "zeref_birth_replug", ROOT / "scripts" / "zeref_birth_replug.py")
birth = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(birth)

PIN = {"training_steps": 53744, "checkpoint_sha256": "a" * 64}


def manifest(step=53744, sha="a" * 64, norm=0.07, live=True):
    return {"provenance": {"training_steps": step,
                           "checkpoint_sha256": sha},
            "parity": {"onnxruntime_python_vs_torch_greedy": "9/9"},
            "conditioning": {
                "spark_slots_18_53_live": live,
                "cond_in_column_norms": {"slots_18_53": norm}},
            "ledger_accounting": {"S_taught_lessons": 5461}}


def meta(age_s=60, vector=None, applied=True):
    born = datetime.now(timezone.utc) - timedelta(seconds=age_s)
    return {"tick": 914, "chain_head": "b" * 64,
            "generated_at_utc": born.isoformat().replace("+00:00", "Z"),
            "cadence": {"stale_after_s": 900},
            "spark_signal": {
                "applied": applied, "presence": "PRESENT",
                "norm": 2.84, "tick": 86066, "saturation_fraction": 0.0,
                "label": "spark state/derivative SIMULATED "
                         "(rigetti.sim.qvm, not QPU); "
                         "respark RECORDED-derived",
                "vector36": vector if vector is not None
                else [0.1] * 36}}


def test_receipts_verify_with_exact_labels():
    for spec in birth.SPECS.values():
        for creature in spec["creatures"]:
            ibm = birth.verify_receipt(birth.SPARK_DIR,
                                       creature["ibm_receipt"])
            assert ibm["label"] == "RECORDED IBM hardware"
            azure = birth.verify_receipt(birth.SPARK_DIR,
                                         creature["azure_receipt"])
            assert "SIMULATED" in azure["label"]
            assert "not QPU" in azure["label"]
            assert azure["backend"] == "rigetti.sim.qvm"


def test_receipt_job_mismatch_fails_closed():
    receipt = dict(birth.SPECS["magmascale"]["creatures"][0]
                   ["ibm_receipt"], job_id="dbwrong")
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_receipt(birth.SPARK_DIR, receipt)


def test_manifest_parity_and_spark_slots():
    out = birth.verify_manifest(PIN, manifest())
    assert out["training_steps"] == 53744
    assert out["spark_slots_18_53_live"] is True
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_manifest(PIN, manifest(step=53424))
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_manifest(PIN, manifest(norm=0.0))
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_manifest(PIN, manifest(live=False))


def test_spark_signal_fresh_applied_nonzero():
    out = birth.verify_spark_signal(meta())
    assert out["applied"] is True
    assert "RECORDED-derived" in out["label"]
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_spark_signal(meta(age_s=5000))
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_spark_signal(meta(vector=[0.0] * 36))
    with pytest.raises(birth.BirthUnavailable):
        birth.verify_spark_signal(meta(applied=False))


def _fetch(url, attempts, delay):
    return manifest() if "manifest" in url else meta()


def test_run_birth_records_verbatim_replies(tmp_path):
    pin_file = tmp_path / "pin.json"
    pin_file.write_text(json.dumps(PIN))
    seen = []

    def ask(prompt):
        seen.append(prompt)
        return {"reply": "BWrr, I see the spark.",
                "lane": "github_actions_local_growing",
                "tag": "zeref-growing-197", "step": 66864,
                "checkpoint_sha256": "c" * 64,
                "public_error": {"http_status": 402}}

    out = tmp_path / "summary.json"
    summary = birth.run_birth("magmascale", out, ask_fn=ask,
                              fetch_fn=_fetch, pin_file=pin_file)
    assert summary["passed"] is True
    assert summary["live_qpu_fired"] is False
    assert summary["consciousness_claim"] is False
    talk = summary["creatures"][0]["talk"]
    assert len(talk) == 5
    assert all(t["reply_verbatim"] == "BWrr, I see the spark."
               for t in talk)
    assert all(t["lane"] == "github_actions_local_growing" for t in talk)
    assert json.loads(out.read_text())["passed"] is True
    assert "db4nlt2mb58s7389er6g" in seen[0]


def test_run_birth_failure_speaker_none_no_invented_reply(tmp_path):
    pin_file = tmp_path / "pin.json"
    pin_file.write_text(json.dumps(PIN))

    def ask(prompt):
        raise birth.BirthUnavailable("both lanes down")

    out = tmp_path / "summary.json"
    summary = birth.run_birth("umbralet", out, ask_fn=ask,
                              fetch_fn=_fetch, pin_file=pin_file)
    assert summary["passed"] is False
    assert summary["speaker"] == "none"
    assert summary["creatures"][0]["talk"] == []
    assert "reply_verbatim" not in out.read_text()


def test_default_birth_ask_forces_free_lane_and_never_probes_retired_host(monkeypatch):
    import sys
    from types import SimpleNamespace

    seen = []
    def ask(prompt, ua, environ):
        seen.append((prompt, ua, environ))
        assert environ["ZEREF_GROWING_LOCAL"] == "1"
        assert environ["ZEREF_GROWING_FREE_LANE_FIRST"] == "1"
        return {"reply": "verbatim"}

    monkeypatch.setenv("ZEREF_GROWING_FREE_LANE_FIRST", "0")
    monkeypatch.setenv("ZEREF_GROWING_LOCAL", "0")
    monkeypatch.setitem(sys.modules, "zeref_growing_door", SimpleNamespace(ask_growing=ask))
    assert birth._default_ask("test") == {"reply": "verbatim"}
    assert len(seen) == 1
