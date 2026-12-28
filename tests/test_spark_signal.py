"""Spark signal wire: cond54 slots 18-53 alive, bounded, labeled, fail closed.

Producer (beastbox.spark_signal) plus its three consumers: training bank,
guest serving, and the Onyxx layer publish. State and derivative blocks
are Rigetti SIMULATED, the respark block is RECORDED-derived, and absent
or stale spark is exact zeros with mask False, never a fake measured zero.
"""
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "models")]

from beastbox.spark_signal import (  # noqa: E402
    absent_signal, apply_to_cond54, spark_signal, spark_signal_series,
    tick_state12)

KEYS = ["000", "001", "010", "011", "100", "101", "110", "111"]
BASE = [44, 53, 20, 35, 20, 29, 24, 31]


def tick(i, at=None):
    vals = [max(1, int(b + 16 * math.sin(i / 7.0 + k) + 5 * math.cos(i / 3.0 + 2 * k)))
            for k, b in enumerate(BASE)]
    vals[0] += 256 - sum(vals)
    counts = dict(zip(KEYS, vals))
    return {"beast_id": "bb-deada969", "simulated": True, "status": "ok",
            "tick": i + 1, "at_epoch": 1.8e9 + 60 * i if at is None else at,
            "growth_source": {"target": "rigetti.sim.qvm", "counts": counts,
                              "shots": 256, "job_id": f"j{i}"}}


def ticks(n=120):
    return [tick(i) for i in range(n)]


def test_state12_is_bounded_and_count_derived():
    y = tick_state12(tick(3))
    assert len(y) == 12 and all(-1.0 <= v <= 1.0 for v in y)
    with pytest.raises(ValueError):
        tick_state12({"growth_source": {"target": "rigetti.sim.qvm",
                                        "counts": {"000": 3}, "shots": 9}})


def test_signal_bounded_with_measured_saturation():
    series = spark_signal_series(ticks(200), now=1.8e9 + 60 * 199 + 30)
    for entry in series:
        vector = entry["vector36"]
        assert len(vector) == 36
        assert all(-1.0 < v < 1.0 for v in vector)
        assert entry["sidecar"]["norm"] < 6.0
    last = series[-1]["sidecar"]
    assert last["applied"] is True and last["presence"] == "PRESENT"
    assert last["norm"] > 0.5
    measured = sum(1 for v in series[-1]["vector36"] if abs(v) > 0.95) / 36
    assert last["saturation_fraction"] == measured
    assert last["saturation_fraction"] < 0.2


def test_labels_exact_per_block():
    sidecar = spark_signal(ticks(80), now=1.8e9 + 60 * 79 + 10)["sidecar"]
    assert sidecar["blocks"]["state"]["source"] == "SIMULATED"
    assert sidecar["blocks"]["derivative"]["source"] == "SIMULATED"
    assert sidecar["blocks"]["respark"]["source"] == "RECORDED-derived"
    assert "not QPU" in sidecar["blocks"]["state"]["label"]
    assert sidecar["blocks"]["respark"]["label"] == "RECORDED-derived/SIMULATED-respark"
    assert sidecar["blocks"]["state"]["slots"] == "18-29"
    assert sidecar["blocks"]["derivative"]["slots"] == "30-41"
    assert sidecar["blocks"]["respark"]["slots"] == "42-53"


def test_absent_and_stale_are_exact_zeros_with_mask_off():
    absent = spark_signal([])
    assert absent["vector36"] == [0.0] * 36
    assert absent["sidecar"]["presence"] == "ABSENT"
    assert absent["sidecar"]["applied"] is False
    assert not any(absent["sidecar"]["mask36"])
    assert absent["sidecar"]["blocks"]["state"]["source"] == "NONE"

    rows = ticks(80)
    stale = spark_signal(rows, now=rows[-1]["at_epoch"] + 10000)
    assert stale["vector36"] == [0.0] * 36
    assert stale["sidecar"]["presence"] == "STALE"
    assert stale["sidecar"]["applied"] is False
    assert not any(stale["sidecar"]["mask36"])
    assert stale["sidecar"]["age_seconds"] == 10000
    # Stale still names the source that failed closed.
    assert stale["sidecar"]["blocks"]["state"]["source"] == "SIMULATED"


def test_future_tick_fails_closed_with_original_timestamp():
    rows = ticks(80)
    at = rows[-1]["at_epoch"]
    result = spark_signal(rows, now=at - 0.05)
    assert result["vector36"] == [0.0] * 36
    sidecar = result["sidecar"]
    assert sidecar["presence"] == "INVALID"
    assert sidecar["applied"] is False
    assert not any(sidecar["mask36"])
    assert sidecar["tick_at_epoch"] == at
    assert sidecar["age_seconds"] < 0


def test_invalid_latest_tick_fails_closed():
    rows = ticks(10)
    rows.append({"beast_id": "bb-deada969", "simulated": True, "status": "ok",
                 "tick": 11, "at_epoch": 1.8e9 + 600,
                 "growth_source": {"target": "rigetti.sim.qvm",
                                   "counts": {"000": 3}, "shots": 9,
                                   "job_id": "bad"}})
    result = spark_signal(rows, now=1.8e9 + 610)
    assert result["vector36"] == [0.0] * 36
    assert result["sidecar"]["presence"] == "INVALID"
    assert result["sidecar"]["applied"] is False


def test_derivative_never_differenced_across_a_gap():
    first = spark_signal(ticks(1), now=1.8e9 + 10)
    assert first["sidecar"]["blocks"]["derivative"]["presence"] == "ABSENT"
    assert first["vector36"][12:24] == [0.0] * 12
    assert not any(first["sidecar"]["mask36"][12:24])
    assert any(first["vector36"][0:12])  # state block still live

    rows = ticks(60) + [tick(200)]  # tick number and time both jump
    gapped = spark_signal(rows, now=rows[-1]["at_epoch"] + 10)
    assert gapped["sidecar"]["blocks"]["derivative"]["presence"] == "INVALID"
    assert gapped["vector36"][12:24] == [0.0] * 12
    assert any(gapped["vector36"][0:12])
    assert gapped["sidecar"]["applied"] is True


def test_deterministic_and_causal():
    rows = ticks(90)
    assert spark_signal(rows) == spark_signal(rows)
    series = spark_signal_series(rows)
    # Causal: entry i does not change when later ticks are appended.
    prefix = spark_signal_series(rows[:40])
    assert prefix[-1]["vector36"] == series[39]["vector36"]
    assert series[0]["sidecar"]["warmup"] is True
    assert series[-1]["sidecar"]["warmup"] is False


def test_apply_to_cond54_touches_only_slots_18_53():
    cond = [0.01 * i for i in range(54)]
    signal = spark_signal(ticks(80))
    out = apply_to_cond54(cond, signal)
    assert out[:18] == cond[:18]
    assert out[18:54] == signal["vector36"]
    zeroed = apply_to_cond54(out, absent_signal("STALE", "test"))
    assert zeroed[:18] == cond[:18] and zeroed[18:54] == [0.0] * 36


def test_gradient_proxy_ab_sparks_on_vs_off():
    """A/B receipt: grad wrt cond_in columns 18-53 is delta outer x.

    Sparks on gives a nonzero gradient proxy norm; sparks off (exact
    zeros) gives exactly zero, which was the dead-column root cause.
    """
    signal = spark_signal(ticks(160), now=1.8e9 + 60 * 159 + 10)
    x_on = signal["vector36"]
    x_off = absent_signal("ABSENT", "ab off arm")["vector36"]
    delta = [0.05 * math.sin(i) for i in range(256)]

    def grad_norm(x):
        return math.sqrt(sum((d * xi) ** 2 for d in delta for xi in x))

    on, off = grad_norm(x_on), grad_norm(x_off)
    assert on > 0.0 and off == 0.0
    assert abs(on - math.sqrt(sum(d * d for d in delta))
               * signal["sidecar"]["norm"]) < 1e-9
    print(f"SPARK_AB grad_proxy_on={on:.6f} grad_proxy_off={off:.6f} "
          f"norm={signal['sidecar']['norm']:.6f} "
          f"saturation={signal['sidecar']['saturation_fraction']:.6f}")


def test_training_bank_vectors_carry_spark_signal(tmp_path, monkeypatch):
    pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    rows = ticks(80)
    path = tmp_path / "ticks.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows))
    monkeypatch.setenv("ZEREF_COND54", "1")
    monkeypatch.setenv("ZEREF_SPARK_TICKS", str(path))
    sys.modules.pop("zeref_continuation_006", None)
    import zeref_continuation_006 as Z
    from beastbox.spark_feed import tick_condition54

    bank = Z.cond54_bank()
    assert bank and all(len(v) == 54 for v in bank)
    # Every bank vector is dosed, and the receipt counter says so.
    assert Z.COND_INFO["spark_signal_rows"] == len(bank)
    assert Z.COND_INFO["spark_signal"]["slots"] == "18-53"
    assert Z.COND_INFO["drop"] == 0.5  # drop unchanged
    assert all(any(v[18:54]) for v in bank)
    # Slots 7 and 12-17 are exactly the routed tick values, unchanged.
    routed = tick_condition54(rows[0])["cond54"]
    from beastbox.cond62 import float32 as _f32
    assert bank[0][7] == _f32(routed[7]) and bank[0][12:18] == [_f32(v) for v in routed[12:18]]
    assert bank[0][18:54] != routed[18:54]


def _latest(row, now):
    good = {"tick": row["tick"], "at_epoch": row["at_epoch"],
            "counts": row["growth_source"]["counts"], "shots": 256,
            "job_id": row["growth_source"]["job_id"]}
    return {"beast_id": "bb-deada969", "simulated": True, "status": "ok",
            "tick": row["tick"], "late": False, "late_by_s": 0.0,
            "label": "Rigetti SIMULATED", "interval_target_s": 60,
            "target": "rigetti.sim.qvm", "last_ok": good,
            "consecutive_failures": 0}


def test_guest_serving_parity_with_producer(tmp_path):
    from beastbox.live_routing import LiveRouter

    rows = ticks(70)
    state = {"i": 0, "now": rows[0]["at_epoch"] + 20}

    def fetch():
        row = rows[min(state["i"], len(rows) - 1)]
        state["i"] += 1
        return _latest(row, state["now"])

    router = LiveRouter(None, scope="public", fetch=fetch, ttl=0,
                        clock=lambda: state["now"])
    out = None
    for row in rows:
        state["now"] = row["at_epoch"] + 20
        out = router.route_turn("guest turn")
    expected = spark_signal(router._spark_history, now=state["now"])
    from beastbox.cond62 import float32 as _f32
    assert out["condition54"][18:54] == [_f32(v) for v in expected["vector36"]]
    assert out["summary"]["spark_signal"]["applied"] is True
    assert out["summary"]["spark_signal"]["norm"] == expected["sidecar"]["norm"]
    assert out["summary"]["spark_signal"]["blocks"]["respark"]["source"] == "RECORDED-derived"


def test_guest_stale_spark_zeroes_slots_18_53():
    from beastbox.live_routing import LiveRouter

    row = tick(0)
    now = row["at_epoch"] + 10000
    router = LiveRouter(None, scope="public",
                        fetch=lambda: _latest(row, now), clock=lambda: now)
    out = router.route_turn("guest turn")
    assert out["condition54"][18:54] == [0.0] * 12 + [0.0] * 12 + [0.0] * 12
    assert out["summary"]["spark_signal"]["presence"] in ("STALE", "ABSENT")
    assert out["summary"]["spark_signal"]["applied"] is False


def test_onyxx_block_and_meta_publish_vector36():
    import zeref_onyxx_layer as layer
    import zeref_onyxx_meta as meta

    rows = ticks(80)
    block = layer.spark_signal_block(rows, rows[-1]["at_epoch"] + 15)
    assert block["applied"] is True and len(block["vector36"]) == 36
    assert any(block["vector36"]) and block["norm"] > 0.5
    assert block["blocks"]["state"]["source"] == "SIMULATED"
    assert block["blocks"]["respark"]["source"] == "RECORDED-derived"
    assert block["tick_age_seconds"] == 15

    absent = layer.spark_signal_block(None, None)
    assert absent["applied"] is False and absent["vector36"] == [0.0] * 36
    assert absent["presence"] == "ABSENT"

    record = {
        "schema": "zeref-onyxx-layer-cycle/v1", "tick": 34,
        "chain_verified": True, "mode": "heartbeat", "chain_seq": 33,
        "chain_head": "a" * 64, "appetite": {"spark_live": None},
        "world_spark": {"state12": [0.1] * 12, "condition54": [0.2] * 54,
                        "state_sha256": "b" * 64,
                        "info": {"steps": 34, "p": 0.92, "activity": 0.04,
                                 "spark_max_abs": 0.18}},
        "her54": {"energy_measured": 1.2, "energy_deterministic": 1.19,
                  "entropy54": 3.4, "polarity_entropy8": 2.0,
                  "output_condition54": [0.25] * 54, "simulated": True},
        "onyxx_sensors": None, "injector": None, "spark_signal": block,
    }
    built = meta.build_meta(record, "1", "owner/repo", "c" * 40,
                            "d" * 64, "e" * 64,
                            generated_at="2026-12-24T00:00:00Z")
    assert built["spark_signal_status"] == "applied"
    assert built["spark_signal"]["vector36"] == block["vector36"]

    del record["spark_signal"]
    built = meta.build_meta(record, "1", "owner/repo", "c" * 40,
                            "d" * 64, "e" * 64,
                            generated_at="2026-12-24T00:00:00Z")
    assert built["spark_signal_status"] == "unavailable"
    assert built["spark_signal"] is None


def test_export_receipt_per_range_column_norms(tmp_path):
    torch = pytest.importorskip("torch")
    np = pytest.importorskip("numpy")
    # The exporter module itself is not importable in this CI torch
    # (torch.jit.script at module level), which is why the existing
    # export contract test is static. Extract the receipt function from
    # source and run the real code against a fake model instead.
    import ast
    source = (ROOT / "scripts" / "zeref_onnx_export.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    fn = next(node for node in tree.body
              if isinstance(node, ast.FunctionDef)
              and node.name == "condition54_weight_receipt")
    namespace = {"torch": torch, "np": np, "json": json, "Path": Path}
    exec(compile(ast.Module(body=[fn], type_ignores=[]),
                 "zeref_onnx_export.py", "exec"), namespace)

    class export:
        condition54_weight_receipt = staticmethod(
            namespace["condition54_weight_receipt"])

    class Config:
        cond54 = True
        cond54_direct = True

    class FakeModel:
        config = Config()

        def __init__(self, live_range):
            weight = torch.zeros(256, 54)
            weight[:, live_range[0]:live_range[1]] = 0.01
            self.cond_in = torch.nn.Linear(54, 256, bias=False)
            with torch.no_grad():
                self.cond_in.weight.copy_(weight)
            self.cond_gain = torch.nn.Parameter(torch.zeros(54))

    (tmp_path / "metadata.json").write_text(json.dumps({
        "training_steps": 100,
        "optimizer_group_param_names": [["cond_in.weight"]],
        "cycle_optimizer_updates": 3,
        "kept_training_steps_total": 100,
    }))
    dead = export.condition54_weight_receipt(FakeModel((12, 18)), tmp_path)
    assert dead["cond_in_column_norms"]["slots_12_17"] > 0.0
    assert dead["cond_in_column_norms"]["slots_18_53"] == 0.0
    assert dead["spark_slots_18_53_live"] is False
    live = export.condition54_weight_receipt(FakeModel((18, 54)), tmp_path)
    assert live["cond_in_column_norms"]["slots_18_53"] > 0.0
    assert live["spark_slots_18_53_live"] is True
    assert set(live["cond_in_column_norms"]) == {
        "slots_0_11", "slots_12_17", "slots_18_53", "slots_54_61"}
    assert live["cond_in_column_norms"]["slots_54_61"] == 0.0
    assert live["step_slots_54_61_live"] is False


def test_published_block_carries_tick_epoch_and_stale_bound():
    from beastbox.spark_signal import STALE_AFTER_S, published_block

    rows = ticks(80)
    block = published_block(spark_signal(rows, now=rows[-1]["at_epoch"] + 15))
    assert block["applied"] is True and len(block["vector36"]) == 36
    assert block["tick"] == rows[-1]["tick"]
    assert block["tick_at_epoch"] == rows[-1]["at_epoch"]
    assert block["tick_age_seconds"] == 15
    assert block["stale_after_s"] == STALE_AFTER_S == 180.0
    assert block["blocks"]["state"]["source"] == "SIMULATED"
    assert block["blocks"]["derivative"]["source"] == "SIMULATED"
    assert block["blocks"]["respark"]["source"] == "RECORDED-derived"


def test_fresh_block_from_ticks_tail_range_fetch():
    """Consumer transport: a Range tail of ticks.jsonl, aged at use time.

    The Onyxx cycle cadence (300 to 600 s) exceeds the 180 s spark
    freshness bound, so a block copied through Onyxx is stale on
    arrival for most of its life. Consumers must fetch the producer
    tail directly and age it when they use it.
    """
    from beastbox import spark_feed

    rows = ticks(80)
    raw = ("\n".join(json.dumps(r) for r in rows) + "\n").encode()
    seen = {}

    class Resp:
        status = 206

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def read(self, n=-1):
            return raw[-seen["tail"]:]

    def opener(req, timeout=0):
        seen["range"] = req.headers.get("Range")
        seen["tail"] = int(seen["range"].split("-")[1])
        return Resp()

    fetched = spark_feed.fetch_ticks_tail(limit=80, opener=opener)
    assert seen["range"].startswith("bytes=-")
    assert [r["tick"] for r in fetched] == [r["tick"] for r in rows]
    block = spark_feed.fresh_spark_block(
        now=rows[-1]["at_epoch"] + 20, ticks=fetched)
    assert block["applied"] is True and block["presence"] == "PRESENT"
    assert block["tick_age_seconds"] == 20
    assert sum(1 for v in block["vector36"] if v != 0.0) == 36
    stale = spark_feed.fresh_spark_block(
        now=rows[-1]["at_epoch"] + 10000, ticks=fetched)
    assert stale["applied"] is False and stale["presence"] == "STALE"
    assert stale["vector36"] == [0.0] * 36


def test_talk_reages_onyxx_spark_and_prefers_fresh_block():
    import zeref_talk_github as talk_mod
    from beastbox.spark_signal import published_block

    rows = ticks(80)
    fresh = published_block(spark_signal(rows, now=rows[-1]["at_epoch"] + 20))
    record = {"spark_signal": dict(fresh), "generated_at_utc": None}
    dyn12 = [0.1] * 12
    # Same block read 10000 s after its tick: exact zeros, STALE label.
    vec, receipt = talk_mod.condition62_from_dyn12(
        dyn12, record, None, now=rows[-1]["at_epoch"] + 10000)
    assert len(vec) == 62 and vec[18:54] == [0.0] * 36
    assert receipt["spark_signal"]["applied"] is False
    assert receipt["spark_signal"]["presence"] == "STALE"
    assert receipt["spark_signal"]["tick_age_seconds"] == 10000
    # A fresh block fetched at use time wins over the stale record copy.
    vec, receipt = talk_mod.condition62_from_dyn12(
        dyn12, record, None, spark_block=fresh,
        now=rows[-1]["at_epoch"] + 20)
    from beastbox.cond62 import float32 as _f32
    assert vec[18:54] == [_f32(v) for v in fresh["vector36"]]
    assert receipt["spark_signal"]["applied"] is True
    assert receipt["spark_signal"]["presence"] == "PRESENT"
    assert receipt["spark_signal"]["source"] == "fresh_spark_block"
    assert receipt["spark_signal"]["tick_age_seconds"] == 20
    # An applied block with no tick epoch cannot be aged: fail closed.
    unageable = dict(fresh)
    unageable.pop("tick_at_epoch")
    vec, receipt = talk_mod.condition62_from_dyn12(
        dyn12, {"spark_signal": unageable}, None,
        now=rows[-1]["at_epoch"] + 20)
    assert vec[18:54] == [0.0] * 36
    assert receipt["spark_signal"]["presence"] == "STALE"
