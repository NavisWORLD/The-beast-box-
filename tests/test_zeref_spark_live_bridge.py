"""The Spark Live Bridge: read the live Spark state, feed it to the loop.

Stdlib only, no network, no model, no writes to the runner. The live
state fixtures here are synthetic; the real runner file is never touched.
"""
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import zeref_appetite_loop as A  # noqa: E402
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


# ---------------------------------------------------------------- validation

def test_validate_accepts_good_fixture():
    got = B.validate_live_spark_state(_good_state(), source="fixture")
    assert got is not None
    assert got["step"] == GOOD_T
    assert got["N"] == GOOD_N
    assert got["norm2"] == pytest.approx(math.sqrt(sum(x * x for x in GOOD_N)))
    assert got["max_abs"] == pytest.approx(0.5)
    assert got["source"] == "fixture"


def test_validate_accepts_matching_stored_norm():
    data = _good_state()
    data["norm2"] = math.sqrt(sum(x * x for x in GOOD_N))
    got = B.validate_live_spark_state(data, source="fixture")
    assert got is not None and got["step"] == GOOD_T


def test_validate_accepts_exact_boundary_values():
    vec = [1.0] + [0.0] * 53
    assert B.validate_live_spark_state(_good_state(vec=vec)) is not None
    vec = [-1.0] + [0.0] * 53
    assert B.validate_live_spark_state(_good_state(vec=vec)) is not None


def test_validate_rejects_out_of_bound_values():
    for bad in (1.5, -1.5, 1.0 + 1e-6, float("nan"), float("inf")):
        vec = [bad] + [0.0] * 53
        assert B.validate_live_spark_state(_good_state(vec=vec)) is None


def test_validate_rejects_wrong_length_vector():
    assert B.validate_live_spark_state(_good_state(vec=[0.0] * 53)) is None
    assert B.validate_live_spark_state(_good_state(vec=[0.0] * 55)) is None
    assert B.validate_live_spark_state(_good_state(vec="not a list")) is None
    assert B.validate_live_spark_state(_good_state(vec=[0.0] * 53 + ["x"])) is None


def test_validate_rejects_bad_step_and_shape():
    assert B.validate_live_spark_state({"t": "123", "N": GOOD_N}) is None
    assert B.validate_live_spark_state({"t": True, "N": GOOD_N}) is None
    assert B.validate_live_spark_state({"t": -1, "N": GOOD_N}) is None
    assert B.validate_live_spark_state({"t": 1.5, "N": GOOD_N}) is None
    assert B.validate_live_spark_state({"N": GOOD_N}) is None
    assert B.validate_live_spark_state({"t": 1}) is None
    assert B.validate_live_spark_state([1, 2, 3]) is None
    assert B.validate_live_spark_state("nope") is None
    assert B.validate_live_spark_state(None) is None


def test_validate_rejects_stored_norm_mismatch():
    data = _good_state()
    data["norm2"] = 999.0
    assert B.validate_live_spark_state(data) is None
    data = _good_state()
    data["norm2"] = "not a number"
    assert B.validate_live_spark_state(data) is None


def test_read_returns_none_on_missing_file(tmp_path):
    assert B.read_live_spark_state(tmp_path / "nope.json") is None


def test_read_returns_none_on_malformed_json(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert B.read_live_spark_state(bad) is None
    bad.write_text(json.dumps({"t": 1, "N": [0.0] * 53}))
    assert B.read_live_spark_state(bad) is None


def test_read_returns_validated_state(tmp_path):
    path = tmp_path / "live.json"
    path.write_text(json.dumps(_good_state()))
    got = B.read_live_spark_state(path)
    assert got is not None and got["step"] == GOOD_T
    assert got["source"] == str(path)


# ---------------------------------------------------------------- the boost

def test_derive_boost_matches_hand_computed_values():
    # N = [0.5, 0, ...]: the leading direction is v_i = 2^-i / ||.||,
    # so v_0 = sqrt(3)/2 to machine precision (4^-54 is below double
    # epsilon) and the branch amplitude is 0.5 * sqrt(3)/2.
    live = B.validate_live_spark_state(
        {"t": 7, "N": [0.5] + [0.0] * 53}, source="hand")
    boost = B.derive_boost(live)
    branch = 0.5 * math.sqrt(3.0) / 2.0
    assert boost["branch_value"] == pytest.approx(branch, abs=1e-15)
    assert boost["branch_sign"] == 1
    rho = math.asin(branch) / branch
    assert boost["rho_estimate"] == pytest.approx(rho, abs=1e-12)
    assert boost["N_next"][0] == pytest.approx(math.sin(rho * 0.5), abs=1e-12)
    assert boost["N_next"][1:] == [0.0] * 53
    assert boost["max_nudge"] == pytest.approx(abs(boost["N_next"][0]))
    assert boost["step"] == 7 and boost["source"] == "hand"


def test_derive_boost_zero_state_is_rho_one():
    live = B.validate_live_spark_state({"t": 0, "N": [0.0] * 54})
    boost = B.derive_boost(live)
    assert boost["branch_value"] == 0.0
    assert boost["branch_sign"] == 0
    assert boost["rho_estimate"] == 1.0
    assert boost["N_next"] == [0.0] * 54


def test_apply_boost_adds_exactly_and_clamps():
    live = B.validate_live_spark_state(_good_state())
    base = [0.0] * 54
    boosted, info, n_next = B.apply_spark_boost(base, live)
    assert boosted == [min(1.0, max(-1.0, x)) for x in n_next]
    assert info["applied"] is True and info["mix"] == B.SPARK_LIVE_MIX
    assert info["step"] == GOOD_T
    assert "N_next" not in info
    hot = [0.9] * 54
    boosted, _, _ = B.apply_spark_boost(hot, live)
    assert all(-1.0 <= x <= 1.0 for x in boosted)
    assert boosted[0] == 1.0
    with pytest.raises(ValueError):
        B.apply_spark_boost([0.0] * 53, live)


def test_resolve_live_spark_forms(tmp_path, monkeypatch):
    assert B.resolve_live_spark(None) is None
    assert B.resolve_live_spark(False) is None
    assert B.resolve_live_spark("not a real value") is None
    path = tmp_path / "live.json"
    path.write_text(json.dumps(_good_state()))
    got = B.resolve_live_spark(path)
    assert got is not None and got["step"] == GOOD_T
    got = B.resolve_live_spark(_good_state())
    assert got is not None and got["source"] == "caller"
    monkeypatch.setenv("ZEREF_SPARK_LIVE_STATE", str(path))
    got = B.resolve_live_spark(True)
    assert got is not None and got["step"] == GOOD_T
    monkeypatch.setenv("ZEREF_SPARK_LIVE_STATE", str(tmp_path / "gone.json"))
    assert B.resolve_live_spark(True) is None


# ---------------------------------------------------------------- the loop

def test_loop_records_spark_live_block_with_fixture():
    live = _good_state()
    record, new_state = A.run_cycle(_heartbeat_state(), spark_live=live)
    block = record["spark_live"]
    assert block is not None
    assert block["step"] == GOOD_T
    assert block["norm2"] == pytest.approx(
        math.sqrt(sum(x * x for x in GOOD_N)))
    assert block["max_abs"] == pytest.approx(0.5)
    assert block["source"] == "caller"
    assert block["applied"] is True
    assert block["branch_value"] == pytest.approx(
        B.derive_boost(B.validate_live_spark_state(live))["branch_value"])
    assert block["rho_estimate"] == pytest.approx(
        B.derive_boost(B.validate_live_spark_state(live))["rho_estimate"])
    assert new_state["spark_state"]["step"] == GOOD_T
    assert len(new_state["spark_state"]["N"]) == 54
    assert record["chain_verified"] is True


def test_loop_boost_is_exactly_additive():
    live = _good_state()
    _, plain = A.run_cycle(_heartbeat_state())
    _, boosted = A.run_cycle(_heartbeat_state(), spark_live=live)
    n_next = B.derive_boost(B.validate_live_spark_state(live))["N_next"]
    for i in range(12):
        want = min(1.0, max(-1.0, plain["state12"][i] + n_next[i]))
        assert boosted["state12"][i] == pytest.approx(want, abs=1e-12)


def test_loop_records_null_without_live_state():
    record, new_state = A.run_cycle(_heartbeat_state())
    assert record["spark_live"] is None
    assert new_state["spark_state"] is None
    record2, _ = A.run_cycle(_heartbeat_state())
    # ts is wall clock receipt time and can cross a second boundary
    # between the two calls. Every deterministic field must match.
    assert {k: v for k, v in record2.items() if k != "ts"} == {
        k: v for k, v in record.items() if k != "ts"}


def test_loop_records_null_on_missing_live_file(tmp_path):
    record, _ = A.run_cycle(_heartbeat_state(),
                            spark_live=str(tmp_path / "gone.json"))
    assert record["spark_live"] is None
    assert record["chain_verified"] is True


def test_loop_with_live_state_is_deterministic():
    live = _good_state()
    r1, _ = A.run_cycle(_heartbeat_state(), spark_live=live)
    r2, _ = A.run_cycle(_heartbeat_state(), spark_live=live)
    assert {k: v for k, v in r1.items() if k != "ts"} == {
        k: v for k, v in r2.items() if k != "ts"}


def test_cli_spark_live_state_round_trip(tmp_path):
    live_path = tmp_path / "live.json"
    live_path.write_text(json.dumps(_good_state()))
    out = tmp_path / "record.json"
    state_out = tmp_path / "state.json"
    rc = A.main(["--state-out", str(state_out), "--out", str(out),
                 "--spark-live-state", str(live_path)])
    assert rc == 0
    record = json.loads(out.read_text())
    assert record["spark_live"] is not None
    assert record["spark_live"]["step"] == GOOD_T
    assert record["spark_live"]["source"] == str(live_path)
    saved = json.loads(state_out.read_text())
    assert saved["spark_state"]["step"] == GOOD_T


def test_cli_missing_live_file_still_succeeds_with_null(tmp_path):
    out = tmp_path / "record.json"
    state_out = tmp_path / "state.json"
    rc = A.main(["--state-out", str(state_out), "--out", str(out),
                 "--spark-live-state", str(tmp_path / "gone.json")])
    assert rc == 0
    record = json.loads(out.read_text())
    assert record["spark_live"] is None
    assert record["chain_verified"] is True
