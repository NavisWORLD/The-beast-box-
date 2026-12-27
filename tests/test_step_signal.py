"""Step signal wire: cond62 slots 54-61 alive, bounded, labeled, fail closed.

Producer (beastbox.step_signal) plus its consumers: model geometry,
training assembly, guest and owner serving, Onyxx publish, exporter
receipt. Pin step, cycle, round phase and lessons are DERIVED;
runner t and phase are RECORDED-derived when fresh and exact zeros
labeled ABSENT or STALE otherwise, never held last.
"""
import json
import math
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "models")]

from beastbox.step_signal import (  # noqa: E402
    SLOT_MAP, absent_step_signal, apply_to_cond, counters_from_pin,
    cycle_from_step, cycle_position, cycle_value, lessons_value,
    pin_step_value, round_phase_values, runner_phase_values,
    runner_t_value, sample_virtual_counters, step_signal)

PIN = {"training_steps": 54704,
       "promotion": {"ledger_accounting": {"S_taught_lessons": 5749}}}


def test_known_values():
    assert pin_step_value(54704) == pytest.approx(0.5312543061029787)
    assert cycle_value(114) == pytest.approx(0.7844763617579847)
    assert runner_t_value(1.1e9) == pytest.approx(0.020693388071214947)
    assert lessons_value(5749) == pytest.approx(0.6408367599234643)
    assert cycle_from_step(54704) == 114
    assert cycle_from_step(55024) == 115
    assert cycle_from_step(14000) is None


def test_full_vector_bounded_and_labeled():
    out = step_signal(pin_step=54704, cycle=114, runner_t=1100000000,
                      runner_age_s=60, applied_in_round=160, lessons=5749)
    vector, sidecar = out["vector8"], out["sidecar"]
    assert len(vector) == 8 and all(-1.0 < v < 1.0 for v in vector)
    assert sidecar["presence"] == "PRESENT" and sidecar["applied"] is True
    assert sidecar["mask8"] == [True] * 8
    assert sidecar["labels"] == ["DERIVED", "DERIVED", "RECORDED-derived",
                                  "RECORDED-derived", "RECORDED-derived",
                                  "DERIVED", "DERIVED", "DERIVED"]
    assert [e["slot"] for e in sidecar["slot_map"]] == list(range(54, 62))
    assert sidecar["counters"]["pin_step"] == 54704
    assert sidecar["runner_age_seconds"] == 60
    sin, cos = round_phase_values(160)
    assert vector[5] == pytest.approx(sin) and vector[6] == pytest.approx(cos)
    rsin, rcos = runner_phase_values(1100000000)
    assert vector[3] == pytest.approx(rsin) and vector[4] == pytest.approx(rcos)


def test_stale_and_unattested_runner_fail_closed():
    stale = step_signal(pin_step=54704, cycle=114, runner_t=1100000000,
                        runner_age_s=99999, lessons=5749)
    assert stale["vector8"][2:5] == [0.0, 0.0, 0.0]
    assert stale["sidecar"]["slot_presence"][2:5] == ["STALE"] * 3
    assert stale["sidecar"]["mask8"][2:5] == [False] * 3
    assert stale["vector8"][0] > 0  # DERIVED slots stay live
    unattested = step_signal(pin_step=54704, runner_t=1100000000)
    assert unattested["vector8"][2:5] == [0.0, 0.0, 0.0]
    assert unattested["sidecar"]["slot_presence"][2] == "ABSENT"
    absent = absent_step_signal("ABSENT", "test")
    assert absent["vector8"] == [0.0] * 8
    assert absent["sidecar"]["applied"] is False


def test_invalid_counters_zero_their_slots():
    out = step_signal(pin_step=-5, cycle="x", runner_t=float("nan"),
                      applied_in_round=None, kept_fraction=2.0,
                      lessons=True)
    assert out["vector8"] == [0.0] * 8
    assert not any(out["sidecar"]["mask8"])
    assert out["sidecar"]["presence"] == "INVALID"
    kept = step_signal(kept_fraction=0.5)
    assert kept["sidecar"]["mask8"][5:7] == [True, True]
    assert kept["sidecar"]["counters"]["applied_in_round"] == 160.0


def test_apply_to_cond_appends_and_overwrites():
    cond = [0.01 * i for i in range(54)]
    signal = step_signal(pin_step=54704, cycle=114, lessons=5749)
    out = apply_to_cond(cond, signal)
    assert len(out) == 62 and out[:54] == cond
    assert out[54:62] == signal["vector8"]
    zeroed = apply_to_cond(out, absent_step_signal("STALE", "test"))
    assert zeroed[:54] == cond and zeroed[54:62] == [0.0] * 8
    with pytest.raises(ValueError):
        apply_to_cond([0.0] * 53, signal)


def test_counters_from_pin():
    assert counters_from_pin(PIN) == {
        "pin_step": 54704, "cycle": 114, "lessons": 5749,
        "applied_in_round": 0.0,
        "round_phase_source": "pin_cycle_position",
        "cycle_position_fraction": 0.0}
    assert counters_from_pin(None) == {}
    assert counters_from_pin({"training_steps": "x"}) == {}


def test_round_phase_outside_training_is_pin_cycle_position():
    # Pin on a cycle boundary: fraction 0, phase of the first
    # training batch, present and labeled, never an absent zero pair.
    out = step_signal(**counters_from_pin(PIN), runner_t=1100000000,
                      runner_age_s=60)
    assert out["sidecar"]["presence"] == "PRESENT"
    assert out["sidecar"]["mask8"] == [True] * 8
    assert out["vector8"][5] == 0.0 and out["vector8"][6] == 0.5
    counters = out["sidecar"]["counters"]
    assert counters["round_phase_source"] == "pin_cycle_position"
    assert counters["cycle_position_fraction"] == 0.0
    assert counters["applied_in_round"] == 0.0
    # Mid-cycle pin advances the fraction linearly inside the trained
    # applied range [0, 320).
    mid = cycle_position(54704 + 160)
    assert mid["cycle_position_fraction"] == pytest.approx(0.5)
    assert mid["phase_steps"] == pytest.approx(160.0)
    # Continuity at the boundary: just before wraps to just after.
    before = round_phase_values(cycle_position(55023)["phase_steps"])
    at = round_phase_values(cycle_position(55024)["phase_steps"])
    assert before[0] == pytest.approx(-0.009817, abs=1e-5)
    assert at == (0.0, 0.5)
    assert abs(before[1] - at[1]) < 0.001
    # Serving phase equals the training producer at the same applied
    # index: shared shape, no distribution change.
    trained = step_signal(pin_step=54704, cycle=114,
                          runner_t=1100000000, runner_age_s=60,
                          applied_in_round=0, lessons=5749)
    assert trained["vector8"] == out["vector8"]
    assert trained["sidecar"]["counters"]["round_phase_source"] == (
        "applied_in_round")
    # Stale runner still fails closed slot by slot while the DERIVED
    # round phase stays present: PARTIAL with the reason named.
    stale = step_signal(**counters_from_pin(PIN), runner_t=1100000000,
                        runner_age_s=99999)
    assert stale["sidecar"]["presence"] == "PARTIAL"
    assert stale["sidecar"]["slot_presence"][2:5] == ["STALE"] * 3
    assert stale["vector8"][2:5] == [0.0, 0.0, 0.0]
    assert stale["sidecar"]["slot_presence"][5:7] == ["PRESENT"] * 2
    assert stale["vector8"][6] == 0.5


def test_virtual_sampling_range_and_consistency():
    for u in (0.0, 0.25, 0.5, 0.99):
        c = sample_virtual_counters(
            u, 1.0 - u - 0.001, parent_step=55024, current_t=1.1e9,
            applied_in_round=37, parent_cycle=115, parent_lessons=5845)
        assert 14000 <= c["pin_step"] <= 55024 * 4
        assert 1e8 <= c["runner_t"] <= 1.1e9 * 4
        assert c["cycle"] == pytest.approx(
            max(1.0, c["pin_step"] * 115 / 55024))
        assert c["lessons"] == pytest.approx(
            max(1.0, c["pin_step"] * 5845 / 55024))
        assert c["step_sample_range"] == [14000.0, 55024 * 4.0]
    # Independent of text by construction: same uniforms, same draw.
    a = sample_virtual_counters(0.3, 0.7, parent_step=55024,
                                current_t=1.1e9, applied_in_round=1)
    b = sample_virtual_counters(0.3, 0.7, parent_step=55024,
                                current_t=1.1e9, applied_in_round=1)
    assert a == b
    with pytest.raises(ValueError):
        sample_virtual_counters(1.0, 0.5, parent_step=55024,
                                current_t=1.1e9, applied_in_round=1)


def _small_cond54(torch):
    from rawrphos.architecture.model import (
        RawrphosConfig, RawrphosLM, upgrade_to_cond54,
        upgrade_to_cond54_direct, upgrade_to_trinity)
    torch.manual_seed(7)
    model = upgrade_to_cond54_direct(upgrade_to_cond54(upgrade_to_trinity(
        RawrphosLM(RawrphosConfig(vocab_size=64, d_model=32, n_heads=2,
                                  n_layers=2, max_seq_len=64)))))
    with torch.no_grad():
        model.cond_gain.fill_(0.3)
        model.cond_in.weight.normal_(0, 0.05)
    return model


def test_upgrade_identity_and_gradient():
    torch = pytest.importorskip("torch")
    from rawrphos.architecture.model import upgrade_to_cond62
    model = _small_cond54(torch).eval()
    assert "cond_extra_dim" not in model.config.to_dict()
    upgraded = upgrade_to_cond62(model).eval()
    assert upgraded.config.cond_extra_dim == 8
    assert upgraded.cond_in.weight.shape == (32, 62)
    assert upgraded.cond_gain.shape == (54,)
    assert torch.equal(upgraded.cond_in.weight[:, :54],
                       model.cond_in.weight)
    assert upgraded.cond_in.weight[:, 54:62].abs().max().item() == 0.0
    ids = torch.tensor([[1, 5, 9, 3]])
    cond54 = torch.rand(1, 54) * 2 - 1
    cond62 = torch.cat([cond54, torch.rand(1, 8) * 2 - 1], -1)
    with torch.no_grad():
        ref = model(ids, condition54=cond54)["logits"]
        diff62 = (ref - upgraded(ids, condition54=cond62)["logits"]).abs().max()
        diff54 = (ref - upgraded(ids, condition54=cond54)["logits"]).abs().max()
    assert diff62.item() == 0.0  # bit-identical at upgrade
    assert diff54.item() == 0.0
    with pytest.raises(ValueError):
        upgraded(ids, condition54=torch.zeros(1, 55))
    upgraded.train()
    loss = upgraded(ids, targets=ids, condition54=cond62)["loss"]
    loss.backward()
    assert upgraded.cond_in.weight.grad[:, 54:62].norm().item() > 0.0


def test_engine_validate_widths():
    pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    from rawrphos.inference.engine import Engine
    assert Engine.validate_condition54([0.0] * 54) == [0.0] * 54
    assert len(Engine.validate_condition54([0.0] * 54, 54, 8)) == 62
    assert len(Engine.validate_condition54([0.0] * 62, 54, 8)) == 62
    assert len(Engine.validate_condition54([0.0] * 54, 62)) == 62
    with pytest.raises(ValueError):
        Engine.validate_condition54([0.0] * 62)  # old checkpoint fails closed
    with pytest.raises(ValueError):
        Engine.validate_condition54([0.0] * 63, 54, 8)


def test_live_router_both_scopes_append_step():
    from beastbox.live_routing import LiveRouter
    for scope in ("public", "owner"):
        router = LiveRouter(None, scope=scope, fetch=lambda: None,
                            clock=lambda: 1.8e9,
                            step_counters=dict(counters_from_pin(PIN)))
        out = router.route_turn("turn")
        assert len(out["condition62"]) == 62
        assert out["condition54"] == out["condition62"]
        sidecar = out["summary"]["step_signal"]
        assert sidecar["counters"]["pin_step"] == 54704
        assert sidecar["slot_presence"][2] == "ABSENT"  # no attestation
        assert out["condition62"][54] == pytest.approx(pin_step_value(54704))
        assert out["condition62"][56:59] == [0.0, 0.0, 0.0]
        # Round phase present from pin cycle position, runner absent:
        # PARTIAL naming exactly the runner slots.
        assert sidecar["presence"] == "PARTIAL"
        assert sidecar["slot_presence"][5:7] == ["PRESENT", "PRESENT"]
        assert out["condition62"][59:61] == [0.0, 0.5]
        assert out["summary"]["condition_width"] == 62


def test_talk_condition62_splices_spark_and_step():
    import zeref_talk_github as talk
    record = {
        # Fresh at use time: tick epoch 20 s before the injected now.
        # An applied block with no tick epoch fails closed as STALE.
        "spark_signal": {"vector36": [0.25] * 36, "applied": True,
                         "presence": "PRESENT", "tick": 7,
                         "tick_at_epoch": 1.8e9, "stale_after_s": 180.0},
        "external_spark": {"live_step": 1100000000, "age_s": 99999,
                           "fresh": False, "stale": True},
    }
    vector, receipt = talk.condition62_from_dyn12(
        [0.1] * 12, record, PIN, now=1.8e9 + 20)
    assert len(vector) == 62
    from beastbox.cond62 import float32 as _f32
    assert vector[:12] == [_f32(0.1)] * 12
    assert vector[12:18] == [0.0] * 6
    assert vector[18:54] == [0.25] * 36
    assert vector[54] == pytest.approx(pin_step_value(54704))
    assert vector[56:59] == [0.0, 0.0, 0.0]  # stale runner, never held
    assert receipt["spark_signal"]["applied"] is True
    assert receipt["step_signal"]["slots"] == "54-61"
    assert receipt["step_signal"]["labels"][2] == "RECORDED-derived"
    assert vector[59:61] == [0.0, 0.5]  # pin cycle position phase
    assert receipt["step_signal"]["slot_presence"][2:5] == ["STALE"] * 3
    assert receipt["step_signal"]["counters"]["round_phase_source"] == (
        "pin_cycle_position")
    # A spliced Onyxx vector stale by its own ages is recomputed, so
    # its runner slots zero labeled STALE instead of held last.
    stale_record = {"step_signal": {
        "vector8": [0.5] * 8, "presence": "PRESENT",
        "mask8": [True] * 8, "slot_presence": ["PRESENT"] * 8,
        "labels": ["DERIVED"] * 8, "counters": {},
        "runner_age_seconds": 1700, "generated_age_seconds": 200},
        "external_spark": {"live_step": 1100000000, "age_s": 99999,
                           "fresh": False, "stale": True}}
    recomputed, stale_receipt = talk.condition62_from_dyn12(
        [0.1] * 12, stale_record, PIN)
    assert recomputed[56:59] == [0.0, 0.0, 0.0]
    # Shared builder contract: runner slots zero labeled STALE by
    # age, round and slow slots keep the block values with ages.
    assert stale_receipt["step_signal"]["source"] == "onyxx_meta_step_signal"
    assert stale_receipt["step_signal"]["slot_presence"][2:5] == ["STALE"] * 3
    assert stale_receipt["step_signal"]["runner_age_seconds"] == 1900
    absent, _ = talk.condition62_from_dyn12([0.1] * 12, {}, PIN)
    assert absent[18:54] == [0.0] * 36


def test_onyxx_block_and_meta_publish_vector8():
    import zeref_onyxx_layer as layer
    import zeref_onyxx_meta as meta
    block = layer.step_signal_block(
        PIN, {"live_step": 1100000000, "age_s": 30, "fresh": True})
    assert len(block["vector8"]) == 8 and block["applied"] is True
    assert block["presence"] == "PRESENT" and block["mask8"] == [True] * 8
    assert block["vector8"][5:7] == [0.0, 0.5]
    assert block["counters"]["runner_t"] == 1100000000
    assert block["labels"][0] == "DERIVED"
    stale = layer.step_signal_block(
        PIN, {"live_step": 1100000000, "age_s": 99999,
              "fresh": False, "stale": True})
    assert stale["vector8"][2:5] == [0.0, 0.0, 0.0]
    assert stale["presence"] == "PARTIAL"
    assert stale["slot_presence"][5:7] == ["PRESENT", "PRESENT"]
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
        "onyxx_sensors": None, "injector": None, "step_signal": block,
    }
    built = meta.build_meta(record, "1", "owner/repo", "c" * 40,
                            "d" * 64, "e" * 64,
                            generated_at="2026-12-25T00:00:00Z")
    assert built["step_signal"]["vector8"] == block["vector8"]
    assert built["step_signal"]["generated_at_utc"] == "2026-12-25T00:00:00Z"
    assert "generated_age_seconds" in built["step_signal"]
    assert built["step_signal_status"] == block["presence"].lower()
    del record["step_signal"]
    built = meta.build_meta(record, "1", "owner/repo", "c" * 40,
                            "d" * 64, "e" * 64,
                            generated_at="2026-12-25T00:00:00Z")
    assert built["step_signal_status"] == "unavailable"
    assert built["step_signal"] is None


def test_training_assembly_step_rows(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    monkeypatch.setenv("ZEREF_COND54", "1")
    monkeypatch.setenv("ZEREF_STEP_SIGNAL", "1")
    sys.modules.pop("zeref_continuation_006", None)
    import zeref_continuation_006 as Z
    assert Z.STEP_SIGNAL is True
    counters = Z.step_parent_counters(
        {"training_steps": 55024, "approved_cycle_count": 115})
    assert counters["parent_step"] == 55024
    vector, draw = Z.step_row_vector(0.5, 0.5, 37, counters)
    assert len(vector) == 8 and all(-1.0 < v < 1.0 for v in vector)
    assert 14000 <= draw["pin_step"] <= 55024 * 4
    model = _small_cond54(torch)
    from rawrphos.architecture.model import upgrade_to_cond62
    model = upgrade_to_cond62(model)
    rows = [[0.1] * 54, [0.0] * 12 + [0.0] * 42]
    assembled = Z.assemble_cond_rows(model, rows, [vector, [0.0] * 8])
    assert [len(r) for r in assembled] == [62, 62]
    assert assembled[0][54:62] == vector
    assert assembled[1][54:62] == [0.0] * 8  # dropped bank row shape
    state_row = Z.assemble_cond_rows(
        model, [[0.2] * 12 + [0.0] * 42], [vector])[0]
    assert state_row[18:54] == [0.0] * 36  # spark zero on state rows
    assert state_row[54:62] == vector  # step kept on state rows


def test_export_receipt_step_norm_and_gate(tmp_path):
    torch = pytest.importorskip("torch")
    np = pytest.importorskip("numpy")
    import ast
    source = (ROOT / "scripts" / "zeref_onnx_export.py").read_text(
        encoding="utf-8")
    tree = ast.parse(source)
    fn = next(node for node in tree.body
              if isinstance(node, ast.FunctionDef)
              and node.name == "condition54_weight_receipt")
    namespace = {"torch": torch, "np": np, "json": json, "Path": Path}
    exec(compile(ast.Module(body=[fn], type_ignores=[]),
                 "zeref_onnx_export.py", "exec"), namespace)
    receipt_fn = namespace["condition54_weight_receipt"]

    class Config:
        cond54 = True
        cond54_direct = True
        cond_extra_dim = 8

    class FakeModel:
        config = Config()

        def __init__(self, step_live):
            weight = torch.zeros(256, 62)
            weight[:, 18:54] = 0.01
            if step_live:
                weight[:, 54:62] = 0.01
            self.cond_in = torch.nn.Linear(62, 256, bias=False)
            with torch.no_grad():
                self.cond_in.weight.copy_(weight)
            self.cond_gain = torch.nn.Parameter(torch.zeros(54))

    def write_meta(trained):
        (tmp_path / "metadata.json").write_text(json.dumps({
            "training_steps": 55024,
            "optimizer_group_param_names": [["cond_in.weight"]],
            "cycle_optimizer_updates": 3,
            "kept_training_steps_total": 100,
            "step_signal": {"trained": trained},
        }))

    write_meta(False)
    untrained = receipt_fn(FakeModel(False), tmp_path)
    assert untrained["cond_width"] == 62
    assert untrained["cond_in_column_norms"]["slots_54_61"] == 0.0
    assert untrained["step_slots_54_61_live"] is False
    assert untrained["step_signal_trained"] is False
    assert [e["slot"] for e in untrained["step_slot_map"]] == list(range(54, 62))
    write_meta(True)
    with pytest.raises(RuntimeError, match="dead step slots"):
        receipt_fn(FakeModel(False), tmp_path)
    live = receipt_fn(FakeModel(True), tmp_path)
    assert live["cond_in_column_norms"]["slots_54_61"] > 0.0
    assert live["step_slots_54_61_live"] is True
    assert live["spark_slots_18_53_live"] is True


def test_tick_synapse_applied_delta_proof():
    torch = pytest.importorskip("torch")
    from rawrphos.architecture.model import tick_synapse_update, upgrade_to_cond62
    torch.manual_seed(3)
    model = upgrade_to_cond62(_small_cond54(torch)).eval()
    before = {k: v.detach().clone() for k, v in model.state_dict().items()}
    spark = step_signal(pin_step=54704, cycle=114, runner_t=1100000000,
                        runner_age_s=30, applied_in_round=37, lessons=5749)
    pre_spark = [[0.4 + 0.01 * i for i in range(36)],
                 [0.2 - 0.01 * i for i in range(36)],
                 [0.3] * 36, [-0.1] * 36]
    pre_step = [spark["vector8"]] * 4
    post = torch.randn(4, 32)
    state = {}
    # Tick arms the trace with no weight move.
    armed = tick_synapse_update(model, pre_spark, pre_step, post,
                                trace_state=state, tick_id="t1",
                                learning_event=False)
    assert armed["applied"] is False
    assert armed["zero_reason"] == "tick_armed_no_learning_event"
    assert armed["trace_norm_after"] > 0.0
    assert torch.equal(model.cond_in.weight.detach(), before["cond_in.weight"])
    receipt = tick_synapse_update(model, pre_spark, pre_step, post,
                                  trace_state=state, tick_id="t2",
                                  spark_age_s=30, runner_age_s=30,
                                  dropped=[False, False, False, True])
    assert receipt["applied"] is True
    assert receipt["eta"] == 2e-4 and receipt["decay"] == 1e-3
    assert receipt["spark_columns_18_53_delta_norm"] - 1e-9 > 0.0
    assert receipt["step_columns_54_61_delta_norm"] > 0.0
    assert receipt["spark_columns_18_53_intended_delta_norm"] >= receipt[
        "spark_columns_18_53_delta_norm"] - 1e-9
    total = math.hypot(receipt["spark_columns_18_53_delta_norm"] - 1e-9,
                       receipt["step_columns_54_61_delta_norm"])
    assert total <= 0.002 + 1e-9
    assert receipt["kappa_mean"] is not None
    assert 0.0 <= receipt["kappa_mean"] <= 1.0
    assert receipt["dropped_rows"] == 1
    assert receipt["trace_norm_after"] == pytest.approx(
        receipt["trace_norm_before"] * 0.5, rel=0.2)
    assert receipt["read_path_drive_norm"] > 0.0
    after = model.state_dict()
    for name, tensor in after.items():
        if name == "cond_in.weight":
            assert torch.equal(tensor[:, :18], before[name][:, :18])
            assert not torch.equal(tensor[:, 18:54], before[name][:, 18:54])
        else:
            assert torch.equal(tensor, before[name]), name
    # Duplicate tick id: no new event, exact zero.
    snapshot = model.cond_in.weight.detach().clone()
    dup = tick_synapse_update(model, pre_spark, pre_step, post,
                              trace_state=state, tick_id="t2")
    assert dup["applied"] is False and dup["zero_reason"] == "duplicate_tick"
    assert torch.equal(model.cond_in.weight.detach(), snapshot)
    # Stale spark and runner: zero delta for those sources, labeled.
    stale = tick_synapse_update(model, pre_spark, pre_step, post,
                                trace_state={}, tick_id="t3",
                                spark_age_s=9999, runner_age_s=99999)
    assert stale["spark_columns_18_53_delta_norm"] == 0.0
    assert "spark_stale" in stale["zero_reason"]
    assert "runner_stale" in stale["zero_reason"]
    # Absent tick: exact zero, applied false.
    absent = tick_synapse_update(model, [0.0] * 36, [0.0] * 8,
                                 torch.randn(32), trace_state={},
                                 tick_id="t4")
    assert absent["applied"] is False
    assert absent["spark_columns_18_53_delta_norm"] == 0.0
    # Caps hold under a huge eta request and round net cap binds.
    capped_state = {"round_net_spark": 0.02, "round_net_step": 0.02}
    capped = tick_synapse_update(model, pre_spark, pre_step, post,
                                 eta=10.0, trace_state=capped_state,
                                 tick_id="t5")
    assert capped["applied"] is False
    assert "round_net_cap" in capped["zero_reason"]
    # Block caps bound growth; pre-existing trained norm is never shrunk.
    assert model.cond_in.weight[:, 54:62].norm().item() <= 0.15 + 1e-6
    with pytest.raises(ValueError):
        tick_synapse_update(model, [2.0] * 36, [0.0] * 8, torch.randn(32))


def test_carried_tick_trace_spend_bounded():
    from beastbox.lived_hebb import tick_trace_spend
    weights = [[0.5] * 12 for _ in range(12)]
    out, receipt = tick_trace_spend(
        weights, [0.8, -0.4] * 6, [0.6, -0.2] * 6, spark_factor=2.0)
    assert receipt["applied"] is True
    assert receipt["delta_norm"] <= 0.01 + 1e-9
    assert receipt["eta"] == 0.005 and receipt["cap"] == 0.01
    assert receipt["pinned_serving_write"] is False
    assert out != weights
    same, absent = tick_trace_spend(weights, [0.0] * 12, [0.5] * 12)
    assert same == weights and absent["applied"] is False


def test_onyxx_tick_synapse_receipt_fresh_not_stale_zeros():
    import zeref_onyxx_layer as layer
    import zeref_onyxx_meta as meta
    pin = dict(PIN)
    pin["promotion"] = {"ledger_accounting": {"S_taught_lessons": 5749},
                        "step_signal": {"tick_synapse": {
                            "updates": 320, "absent_updates": 4,
                            "spark_columns_18_53_delta_norm_total": 1.25,
                            "step_columns_54_61_delta_norm_total": 0.5,
                            "spark_columns_18_53_delta_norm_max": 0.008,
                            "step_columns_54_61_delta_norm_max": 0.004,
                            "eta": 0.001, "delta_norm_cap": 0.01}}}
    block = layer.step_signal_block(pin, None)
    syn = block["tick_synapse"]
    assert syn["status"] == "applied" and syn["applied"] is True
    assert syn["spark_columns_18_53_delta_norm_total"] == 1.25
    assert syn["step_columns_54_61_delta_norm_total"] == 0.5
    assert syn["source"] == "pin_promotion_step_signal_receipt"
    bare = layer.step_signal_block(PIN, None)["tick_synapse"]
    assert bare["status"] == "unavailable"
    assert bare["spark_columns_18_53_delta_norm_total"] is None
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
        "onyxx_sensors": None, "injector": None, "step_signal": block,
    }
    built = meta.build_meta(record, "1", "owner/repo", "c" * 40,
                            "d" * 64, "e" * 64,
                            generated_at="2026-12-25T00:00:00Z")
    assert built["tick_synapse_status"] == "applied"
    assert built["tick_synapse"]["updates"] == 320
    assert built["step_signal"]["tick_synapse"]["eta"] == 0.001


def test_tick_synapse_receipt_propagates_through_parallel_legs():
    # 2026-12-26 cycle 116: leg STEP_INFO tick_synapse accumulator was
    # lost in aggregation, checkpoint receipt empty, manifest and
    # Onyxx tick_synapse unavailable despite applied deltas.
    src = (ROOT / "scripts/zeref_continuation_006.py").read_text() \
        if "ROOT" in globals() else None
    if src is None:
        from pathlib import Path as _P
        src = (_P(__file__).resolve().parents[1]
               / "scripts/zeref_continuation_006.py").read_text()
    assert '"step_signal":json.loads(json.dumps(STEP_INFO))' in src
    assert "step_infos[ci]=d[\"step_signal\"]" in src
    assert "ZEREF_STEP_SIGNAL_RECEIPT_RESTORED=" in src
    assert 'COND_INFO.update({"step_signal":STEP_INFO,' in src


def test_tick_synapse_exact_destination_caps_and_stale_columns():
    torch = pytest.importorskip("torch")
    from rawrphos.architecture.model import tick_synapse_update, upgrade_to_cond62
    torch.manual_seed(613)
    model = upgrade_to_cond62(_small_cond54(torch)).eval()
    state = {}
    for tick in range(40):
        before = model.cond_in.weight.detach().double().clone()
        net = [state.get("round_net_" + name, 0.0) for name in ("spark", "step")]
        stale = tick == 2
        r = tick_synapse_update(model, torch.rand(8, 36), torch.rand(8, 8),
                                 torch.randn(8, 32), eta=2.0, tick_id=tick,
                                 trace_state=state, runner_age_s=481 if stale else 12)
        delta = model.cond_in.weight.detach().double() - before
        norms = [float(delta[:, 18:54].norm()), float(delta[:, 54:62].norm())]
        assert math.hypot(*norms) <= 0.002
        for k, (name, band) in enumerate((("spark", "18_53"), ("step", "54_61"))):
            measured = r[f"{name}_columns_{band}_delta_norm"]
            assert abs(norms[k] - measured) < 1e-15
            assert state["round_net_" + name] == net[k] + measured
            assert state["round_net_" + name] <= 0.02
        if stale:
            assert "runner_stale" in r["zero_reason"]
            assert torch.count_nonzero(delta[:, 56:59]).item() == 0
            assert torch.count_nonzero(state["trace"][38:41]).item() == 0
    assert state["round_net_step"] > 0.01
    assert state["round_net_spark"] > 0.01


def test_onyxx_publication_uses_original_runner_clock_and_serving_bound():
    import zeref_onyxx_layer as layer
    from datetime import datetime, timezone
    now = datetime(2026, 12, 27, 9, 30, tzinfo=timezone.utc).timestamp()
    receipt = {"live_step": 1199050000, "age_s": 30, "fresh": True,
               "step_at": "2026-12-27T09:21:59Z",
               "transport": {"method": "github_immutable_commit_blob_verified"}}
    expired = layer.step_signal_block(PIN, receipt, now=now)
    assert expired["runner_age_seconds"] == 481
    assert expired["mask8"] == [True, True, False, False, False, True, True, True]
    assert expired["vector8"][2:5] == [0.0]*3
    assert expired["slot_presence"][2:5] == ["STALE"]*3
    fresh = layer.step_signal_block(PIN, receipt, now=now-1)
    assert fresh["runner_age_seconds"] == 480
    assert fresh["mask8"] == [True]*8
    assert expired["runner_transport"] == receipt["transport"]
    assert fresh["runner_step_at"] == receipt["step_at"]
