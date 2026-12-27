"""Bounded tick synapse and selected checkpoint receipt contracts."""
import pytest
from test_step_signal import PIN, _small_cond54


def test_tick_synapse_signed_round_displacement_and_threshold():
    torch = pytest.importorskip("torch")
    from rawrphos.architecture.model import tick_synapse_update, upgrade_to_cond62
    torch.manual_seed(91)
    model = upgrade_to_cond62(_small_cond54(torch)).eval()
    pre = torch.stack((torch.ones(36)*0.4, torch.ones(36)*-0.4))
    post = torch.stack((torch.arange(32), -torch.arange(32))).float()
    step = torch.zeros(2, 8)
    before = model.cond_in.weight.detach().clone()
    state = {}
    tiny = tick_synapse_update(model, pre, step, post, eta=1e-13, decay=0,
                               trace_state=state, tick_id="tiny")
    assert tiny["spark_columns_18_53_intended_delta_norm"] > 0
    assert tiny["applied_threshold"] == 1e-9
    assert tiny["applied"] is False and tiny["applied_delta_norm"] == 0.0
    assert torch.equal(model.cond_in.weight, before)
    first = tick_synapse_update(model, pre, step, post, eta=1e-4, decay=0,
                                trace_state=state, tick_id="first")
    assert first["applied"] and first["spark_intended_applied_cosine"] > 0.99
    first_delta = model.cond_in.weight.detach().double() - before.double()
    # The optimizer can move the columns between synapse writes, but such
    # movement cannot masquerade as a synapse event or spend its budget.
    with torch.no_grad():
        model.cond_in.weight[:, 18:54].add_(0.0001)
    middle = model.cond_in.weight.detach().double().clone()
    second = tick_synapse_update(model, -pre, step, post, eta=1e-4, decay=0,
                                 trace_state=state, tick_id="reverse")
    second_delta = model.cond_in.weight.detach().double() - middle
    signed = (first_delta + second_delta)[:, 18:54]
    assert second["spark_round_displacement_complete"]
    assert second["spark_round_displacement_after"] == pytest.approx(float(signed.norm()), abs=1e-15)
    assert torch.equal(state["round_tick_displacement_spark"], signed)
    assert second["spark_round_displacement_after"] < second["spark_round_path_after"] <= 0.02
    assert second["spark_intended_applied_cosine"] > 0.99


def test_tick_synapse_kept_checkpoint_restore_hash():
    torch = pytest.importorskip("torch")
    from rawrphos.architecture.model import (
        tick_synapse_checkpoint_receipt, tick_synapse_update, upgrade_to_cond62)
    torch.manual_seed(92)
    model = upgrade_to_cond62(_small_cond54(torch)).eval()
    baseline = model.cond_in.weight.detach().clone()
    first = tick_synapse_update(model, torch.rand(4, 36), torch.rand(4, 8),
                                torch.randn(4, 32), tick_id="a")
    assert first["applied"]
    kept = tick_synapse_checkpoint_receipt(model, baseline)
    snapshot = {k: v.detach().clone() for k, v in model.state_dict().items()}
    with torch.no_grad():
        model.cond_in.weight[:, 18:54].add_(0.0001)
    with pytest.raises(ValueError, match="block hash mismatch"):
        tick_synapse_checkpoint_receipt(model, expected_sha256=kept["weights_sha256"])
    model.load_state_dict(snapshot)
    restored = tick_synapse_checkpoint_receipt(model, expected_sha256=kept["weights_sha256"])
    assert restored["hash_verified"]
    assert kept["spark_total_displacement_from_round_start"] == first["spark_columns_18_53_delta_norm"]


def test_onyxx_zero_attempts_do_not_report_applied_learning():
    import zeref_onyxx_layer as layer
    pin = dict(PIN)
    pin["promotion"] = {"step_signal": {"tick_synapse": {
        "updates": 320, "absent_updates": 320,
        "spark_columns_18_53_delta_norm_max": 0.0,
        "step_columns_54_61_delta_norm_max": 0.0}}}
    syn = layer.step_signal_block(pin, None)["tick_synapse"]
    assert syn["status"] == "recorded" and syn["applied"] is False
    assert syn["applied_updates"] is None
    assert syn["spark_columns_18_53_intended_delta_norm_total"] is None
    assert syn["step_columns_54_61_intended_delta_norm_total"] is None


def test_onyxx_tick_synapse_carries_intended_totals():
    import zeref_onyxx_layer as layer
    pin = dict(PIN)
    pin["promotion"] = {"step_signal": {"tick_synapse": {
        "updates": 304, "attempted_updates": 304, "applied_updates": 141,
        "absent_updates": 163, "applied_threshold": 1e-9,
        "spark_columns_18_53_delta_norm_total": 0.02,
        "step_columns_54_61_delta_norm_total": 0.02,
        "spark_columns_18_53_delta_norm_max": 0.001,
        "step_columns_54_61_delta_norm_max": 0.001,
        "spark_columns_18_53_intended_delta_norm_total": 0.041,
        "step_columns_54_61_intended_delta_norm_total": 0.056,
        "spark_columns_18_53_intended_delta_norm_max": 0.002,
        "step_columns_54_61_intended_delta_norm_max": 0.003}}}
    syn = layer.step_signal_block(pin, None)["tick_synapse"]
    assert syn["applied"] is True
    assert syn["spark_columns_18_53_intended_delta_norm_total"] == 0.041
    assert syn["step_columns_54_61_intended_delta_norm_total"] == 0.056
    assert syn["spark_columns_18_53_intended_delta_norm_max"] == 0.002
    assert syn["step_columns_54_61_intended_delta_norm_max"] == 0.003
    assert syn["source_pin_step"] == pin["training_steps"]
