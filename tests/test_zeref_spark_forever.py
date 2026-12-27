"""Tests for the Spark forever runner recorded bias re-seed.

The runner file is loaded by path because scripts/ is not a package.
No dice table file is needed: draw tests use a small synthetic table
only to check the position and packing arithmetic, never labelled
RECORDED. The RECORDED label is asserted to require the pinned sha.
"""
import hashlib
import importlib.util
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "zeref_spark_forever", ROOT / "scripts" / "zeref_spark_forever.py")
sf = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sf)


def test_pinned_table_identity():
    assert sf.TABLE_BITS == 11354112
    assert sf.TABLE_BYTES == 1419264
    assert sf.TABLE_SHA256 == (
        "fdd6ad7f41578b9654adc168d4982a3b7f787d355543915e3"
        "bac7bc317f910d5")
    assert sf.TABLE_LABEL == "RECORDED"


def test_draw_52_position_and_packing():
    table = bytes([0xFF] * sf.TABLE_BYTES)
    seed = "spark-amplitude-reseed:v1:756090000:0"
    value, pos = sf.draw_52(table, seed)
    want_pos = int(hashlib.sha256((seed + "|0").encode()).hexdigest()[:13],
                   16) % (sf.TABLE_BITS - 52)
    assert pos == want_pos == 9185202
    assert value == (1 << 52) - 1
    zero = bytes(sf.TABLE_BYTES)
    value0, pos0 = sf.draw_52(zero, seed)
    assert (value0, pos0) == (0, want_pos)


def test_epoch_bias_bounded():
    cfg = {"t0": 756090000, "epoch_steps": 10000, "c_max": 0.0002,
           "seed_prefix": "spark-amplitude-reseed:v1"}
    _P, v = sf.build_operator()
    table = bytes([0xA5] * sf.TABLE_BYTES)
    for t in (756090000, 756100000, 756500000, 900000000):
        epoch, c, offset, b = sf.epoch_bias(cfg, table, v, t)
        assert epoch == (t - cfg["t0"]) // cfg["epoch_steps"]
        assert abs(c) <= cfg["c_max"]
        assert 0 <= offset < sf.TABLE_BITS - 52
        assert len(b) == 54
        assert max(abs(x) for x in b) <= cfg["c_max"] * max(abs(x) for x in v)


def test_sine_bound_and_amplitude_recovery():
    P, v = sf.build_operator()
    cfg = {"t0": 0, "epoch_steps": 10000, "c_max": 0.0002,
           "seed_prefix": "spark-amplitude-reseed:v1"}
    table = bytes([0xFF] * sf.TABLE_BYTES)
    # All-ones table gives u near 1, c near +c_max every epoch. This is
    # a synthetic arithmetic fixture, not a recorded draw.
    N = [7.0e-05 * x / v[0] for x in v]
    epoch, c, _offset, b = sf.epoch_bias(cfg, table, v, 0)
    for t in range(20000):
        e_now = t // cfg["epoch_steps"]
        if e_now != epoch:
            epoch, c, _offset, b = sf.epoch_bias(cfg, table, v, t)
        N = sf.step(N, P, b)
        assert max(abs(x) for x in N) <= 1.0
    assert sf.norm2(N) > 0.05


def test_zero_bias_decays():
    P, v = sf.build_operator()
    N = [0.25 * x for x in v]
    b = [0.0] * 54
    start = sf.norm2(N)
    for _ in range(10000):
        N = sf.step(N, P, b)
    assert sf.norm2(N) < start / 4
    assert max(abs(x) for x in N) <= 1.0


def _state(t, fill):
    return {"t": t, "N": [fill] * 54}


def test_checkpoint_atomic_no_tmp_and_bak_matches(tmp_path):
    state = tmp_path / "state.json"
    sf.save_state_atomic(str(state), 776730000, [0.001] * 54)
    saved = json.loads(state.read_text())
    assert {k: saved[k] for k in ("t", "N")} == _state(776730000, 0.001)
    assert saved["schema"] == sf.CHECKPOINT_SCHEMA and sf.valid_checkpoint(saved)
    assert saved["checkpoint_at_utc"] and saved["checkpoint_sha256"]
    bak = tmp_path / "state.json.bak"
    assert bak.read_bytes() == state.read_bytes()
    assert not (tmp_path / "state.json.tmp").exists()
    assert not (tmp_path / "state.json.bak.tmp").exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "state.json", "state.json.bak"]


def test_load_state_truncated_primary_falls_back_to_bak(tmp_path):
    state = tmp_path / "state.json"
    sf.save_state_atomic(str(state), 776410000, [0.002] * 54)
    state.write_bytes(b"")  # 2026-12-21 incident: 0 byte truncation
    loaded = sf.load_state(str(state))
    assert {k: loaded[k] for k in ("t", "N")} == _state(776410000, 0.002)
    assert sf.valid_checkpoint(loaded)


def test_load_state_corrupt_primary_falls_back_to_bak(tmp_path):
    state = tmp_path / "state.json"
    sf.save_state_atomic(str(state), 776420000, [0.003] * 54)
    state.write_text('{"t": 776420000, "N": [0.003,')
    loaded = sf.load_state(str(state))
    assert {k: loaded[k] for k in ("t", "N")} == _state(776420000, 0.003)
    assert sf.valid_checkpoint(loaded)


def test_load_state_valid_primary_preferred_over_bak(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps(_state(200, 0.2)))
    (tmp_path / "state.json.bak").write_text(json.dumps(_state(100, 0.1)))
    assert sf.load_state(str(state)) == _state(200, 0.2)


def test_load_state_rejects_malformed_primary_then_uses_bak(tmp_path):
    state = tmp_path / "state.json"
    state.write_text(json.dumps({"t": -1, "N": [0.0] * 54}))
    (tmp_path / "state.json.bak").write_text(json.dumps(_state(300, 0.3)))
    assert sf.load_state(str(state)) == _state(300, 0.3)
    state.write_text(json.dumps({"t": 400, "N": [0.0] * 53}))
    assert sf.load_state(str(state)) == _state(300, 0.3)


def test_load_state_none_when_both_unusable(tmp_path):
    state = tmp_path / "state.json"
    assert sf.load_state(str(state)) is None
    state.write_bytes(b"")
    (tmp_path / "state.json.bak").write_text("not json")
    assert sf.load_state(str(state)) is None
