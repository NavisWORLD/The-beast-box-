"""The Spark Brain Injector: live, concurrent, autonomous injection.

Stdlib only, no network, no writes to the runner, the pin, the Talk
thread, or any training file. Live-state fixtures here are synthetic;
the real runner file is never touched.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_appetite_loop as A  # noqa: E402
import zeref_spark_injector as I  # noqa: E402
import zeref_spark_live_bridge as B  # noqa: E402

GOOD_N = [0.5 * (0.5 ** i) for i in range(54)]
GOOD_T = 1234567


def _good_state(t=GOOD_T, vec=None):
    return {"t": t, "N": list(GOOD_N if vec is None else vec)}


def _heartbeat_state():
    return {
        "tick": 0,
        "state12": [0.0] * 12,
        "weights": {},
        "ledger": [],
        "spark_state": None,
        "memory": {
            "visited_nodes": [],
            "recent_nodes": [],
            "current_node": "",
            "adjacent_ids": [],
            "confusion_residual": 0.0,
        },
    }


def _study_event():
    return {
        "question": "What is the fort?",
        "narration": "The fort is a strong place where people stay safe.",
        "source": "https://en.wikipedia.org/wiki/Fortification",
        "license": "CC-BY-SA-4.0",
        "topic": "fort",
    }


def _receipt_file(tmp_path, live=None, ticks=1):
    path = tmp_path / "injections.jsonl"
    state54 = None
    receipts = []
    for _ in range(ticks):
        receipt, state54, _note = I.do_tick(
            path, live_state=(live if live is not None else _good_state()),
            state54=state54)
        assert receipt is not None
        receipts.append(receipt)
    return path, receipts, state54


# ---------------------------------------------------------------- blending

def test_blend_mix_quarter_exact():
    out = I.blend_condition54([0.0] * 54, [0.4] * 54)
    assert len(out) == 54
    assert all(x == pytest.approx(0.1) for x in out)


def test_blend_reclamps_both_ends():
    out = I.blend_condition54([0.9] * 54, [0.9] * 54)
    assert all(x == 1.0 for x in out)
    out = I.blend_condition54([-0.9] * 54, [-0.9] * 54)
    assert all(x == -1.0 for x in out)


def test_blend_rejects_bad_length_and_nonfinite():
    with pytest.raises(ValueError):
        I.blend_condition54([0.0] * 53, [0.0] * 54)
    with pytest.raises(ValueError):
        I.blend_condition54([0.0] * 54, [float("nan")] + [0.0] * 53)


def test_blend_rejects_out_of_bound_step():
    with pytest.raises(ValueError):
        I.blend_condition54([0.0] * 54, [1.5] + [0.0] * 53)


# ---------------------------------------------------------------- one tick

def test_tick_writes_chained_receipt(tmp_path):
    path = tmp_path / "injections.jsonl"
    receipt, blended, note = I.do_tick(path, live_state=_good_state())
    assert note == "injected"
    assert receipt["seq"] == 0
    assert receipt["prev"] == "genesis"
    assert len(blended) == 54
    assert all(-1.0 <= x <= 1.0 for x in blended)
    p = receipt["payload"]
    assert p["schema"] == I.SCHEMA
    assert p["live_step"] == GOOD_T
    assert p["mix"] == 0.25
    assert p["branch_sign"] == 1
    assert p["norm2"] == pytest.approx(math.sqrt(sum(x * x for x in GOOD_N)))
    assert p["condition54_max_abs"] <= 1.0
    assert len(p["condition54"]) == 54 and len(p["spark_n"]) == 54
    assert p["condition54"] == [pytest.approx(x) for x in blended]
    assert p["state12_rms"] == pytest.approx(
        math.sqrt(sum(x * x for x in blended[:12]) / 12))
    want = I._sha256_obj({"seq": receipt["seq"], "prev": receipt["prev"],
                          "payload": p})
    assert receipt["hash"] == want
    assert path.exists()


def test_three_ticks_chain_and_verify(tmp_path):
    path, receipts, _state = _receipt_file(tmp_path, ticks=3)
    assert [r["seq"] for r in receipts] == [0, 1, 2]
    assert receipts[1]["prev"] == receipts[0]["hash"]
    assert receipts[2]["prev"] == receipts[1]["hash"]
    ok, bad = I.verify_receipts(path)
    assert ok is True and bad is None


def test_tick_resumes_from_last_receipt(tmp_path):
    path, receipts, state54 = _receipt_file(tmp_path, ticks=2)
    resumed, blended2, _note = I.do_tick(path, live_state=_good_state())
    assert resumed["seq"] == 2
    assert resumed["prev"] == receipts[1]["hash"]
    # A resumed tick blends from receipt 1's condition54, not from zeros.
    live = B.validate_live_spark_state(_good_state(), source="caller")
    n_next = B.derive_boost(live)["N_next"]
    want = I.blend_condition54(receipts[1]["payload"]["condition54"], n_next)
    assert blended2 == [pytest.approx(x) for x in want]
    # And it differs from a fresh-start tick on the same live state.
    fresh, blended_fresh, _n = I.do_tick(
        tmp_path / "other.jsonl", live_state=_good_state())
    assert resumed["payload"]["condition54"] != fresh["payload"]["condition54"]


def test_tick_skips_missing_live_state(tmp_path):
    path = tmp_path / "injections.jsonl"
    receipt, state54, note = I.do_tick(
        path, live_path=str(tmp_path / "no-such-state.json"))
    assert receipt is None
    assert "no valid live Spark state" in note
    assert state54 == [0.0] * 54
    assert not path.exists()


def test_tick_skips_invalid_live_state(tmp_path):
    path = tmp_path / "injections.jsonl"
    bad = _good_state(vec=[2.0] + GOOD_N[1:])
    receipt, _state, note = I.do_tick(path, live_state=bad)
    assert receipt is None
    assert "no valid live Spark state" in note
    assert not path.exists()


def test_verify_receipts_detects_tamper(tmp_path):
    path, _receipts, _state = _receipt_file(tmp_path, ticks=2)
    lines = path.read_text(encoding="utf-8").splitlines()
    entry = json.loads(lines[1])
    entry["payload"]["gain"] = 9.99
    lines[1] = json.dumps(entry, sort_keys=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    ok, bad = I.verify_receipts(path)
    assert ok is False and bad == 1


# ---------------------------------------------------------------- freshness

def test_read_latest_fresh_vs_stale(tmp_path):
    path, _receipts, _state = _receipt_file(tmp_path, ticks=1)
    receipt, fresh = I.read_latest_receipt(path)
    assert receipt is not None and fresh is True
    old = time.time() - 600
    os.utime(path, (old, old))
    receipt, fresh = I.read_latest_receipt(path)
    assert receipt is not None and fresh is False


def test_read_latest_missing_and_empty(tmp_path):
    receipt, fresh = I.read_latest_receipt(tmp_path / "missing.jsonl")
    assert receipt is None and fresh is False
    empty = tmp_path / "empty.jsonl"
    empty.write_text("", encoding="utf-8")
    receipt, fresh = I.read_latest_receipt(empty)
    assert receipt is None and fresh is False


def test_resolve_receipt_forms(tmp_path):
    receipt, fresh = I.resolve_injection_receipt(None)
    assert receipt is None and fresh is False
    path, receipts, _state = _receipt_file(tmp_path, ticks=1)
    receipt, fresh = I.resolve_injection_receipt(str(path))
    assert receipt is not None and fresh is True
    assert receipt["seq"] == 0
    flat = dict(receipts[0]["payload"])
    flat["seq"] = 0
    receipt, fresh = I.resolve_injection_receipt(flat)
    assert receipt is not None and fresh is True
    receipt, fresh = I.resolve_injection_receipt(12345)
    assert receipt is None and fresh is False


# ---------------------------------------------------------------- heartbeat wiring

def test_heartbeat_uses_fresh_receipt(tmp_path):
    path, receipts, _state = _receipt_file(tmp_path, ticks=2)
    record, new_state = A.run_cycle(
        _heartbeat_state(), injection_receipts=str(path))
    assert record["mode"] == "heartbeat"
    block = record["spark_live"]
    assert block is not None
    assert block["source"] == "spark-brain-injector"
    assert block["receipt_seq"] == 1
    assert block["live_step"] == GOOD_T
    assert block["fresh"] is True
    assert block["applied"] is True
    assert block["mix"] == 0.25
    want54 = receipts[1]["payload"]["condition54"]
    assert new_state["state12"] == [pytest.approx(x) for x in want54[:12]]
    assert new_state["spark_state"]["step"] == GOOD_T
    assert new_state["spark_state"]["N"] == [
        pytest.approx(x) for x in receipts[1]["payload"]["spark_n"]]
    assert record["rms_12d"] == pytest.approx(
        math.sqrt(sum(x * x for x in want54[:12]) / 12))


def test_heartbeat_ignores_stale_receipt(tmp_path):
    path, _receipts, _state = _receipt_file(tmp_path, ticks=1)
    old = time.time() - 600
    os.utime(path, (old, old))
    plain_record, plain_state = A.run_cycle(_heartbeat_state())
    record, new_state = A.run_cycle(
        _heartbeat_state(), injection_receipts=str(path))
    assert record["spark_live"] is None
    assert new_state["state12"] == plain_state["state12"]
    assert record["rms_12d"] == plain_record["rms_12d"]


def test_heartbeat_ignores_missing_receipts(tmp_path):
    record, _new_state = A.run_cycle(
        _heartbeat_state(),
        injection_receipts=str(tmp_path / "no-receipts.jsonl"))
    assert record["spark_live"] is None
    assert record["mode"] == "heartbeat"


def test_heartbeat_without_receipts_is_unchanged():
    record, new_state = A.run_cycle(_heartbeat_state())
    assert record["spark_live"] is None
    assert record["mode"] == "heartbeat"


def test_study_mode_ignores_injection_receipt(tmp_path):
    path, _receipts, _state = _receipt_file(tmp_path, ticks=1)
    record, _new_state = A.run_cycle(
        A.initial_state(), study_event=_study_event(),
        injection_receipts=str(path))
    assert record["mode"] == "study"
    assert record["spark_live"] is None


# ---------------------------------------------------------------- CLI

def test_cli_once_round_trip(tmp_path, monkeypatch):
    live_file = tmp_path / "live.json"
    live_file.write_text(json.dumps(_good_state()), encoding="utf-8")
    receipts = tmp_path / "injections.jsonl"
    rc = I.main(["--once", "--receipts", str(receipts),
                 "--live-state", str(live_file)])
    assert rc == 0
    ok, bad = I.verify_receipts(receipts)
    assert ok is True and bad is None
    lines = receipts.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["seq"] == 0


def test_cli_once_missing_live_state_fails_closed(tmp_path):
    receipts = tmp_path / "injections.jsonl"
    rc = I.main(["--once", "--receipts", str(receipts),
                 "--live-state", str(tmp_path / "missing.json")])
    assert rc == 2
    assert not receipts.exists()


def test_loop_cli_injection_receipts_round_trip(tmp_path):
    path, _receipts, _state = _receipt_file(tmp_path, ticks=1)
    state_out = tmp_path / "state.json"
    out = tmp_path / "record.json"
    rc = A.main(["--state-out", str(state_out), "--out", str(out),
                 "--injection-receipts", str(path)])
    assert rc == 0
    record = json.loads(out.read_text(encoding="utf-8"))
    assert record["mode"] == "heartbeat"
    assert record["spark_live"]["source"] == "spark-brain-injector"
