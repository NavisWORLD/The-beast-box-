"""Full-62 recorded row consumer and actual vector effect contract."""
import sys
import pytest

sys.path[:0] = ["models", "scripts", "."]
from zeref_recorded_cond62_train import (
    SOURCE, recorded_cond62, override_recorded, receipt_counts)


def row(v=0.2):
    return {"recorded_cond62": [0.0] + [v]*53 + [-v]*8,
            "recorded_cond62_mask": [True]*62, "recorded_cond_source": SOURCE,
            "input": [1, 2, 3], "target": [-100, 4, 5]}


def test_legitimate_zero_and_full_step_override():
    r = row()
    state, steps, rec = override_recorded(r, [0.9]*54, [0.8]*8, False)
    assert state == r["recorded_cond62"][:54]
    assert steps == [-0.2]*8
    assert state[0] == 0.0 and rec["mask"][0] is True
    assert rec["status"] == "applied"
    assert receipt_counts([rec])["blocks"] == {"dyn12": 12, "her54": 6, "spark": 36, "step": 8}


@pytest.mark.parametrize("field,value", [
    ("recorded_cond62_mask", [True]*61),
    ("recorded_cond62_mask", [1]*62),
    ("recorded_cond62_mask", [True]+[False]*61),
    ("recorded_cond62", [0.0]*61),
    ("recorded_cond62", [0.0]*61+[float("nan")]),
    ("recorded_cond62", [0.0]*61+[2]),
    ("recorded_cond62", [0.0]*61+[True]),
    ("recorded_cond62", [0.0]*61+[10**400]),
    ("recorded_cond_source", "MEASURED"),
])
def test_invalid_recording_cannot_splice(field, value):
    r = row()
    r[field] = value
    assert recorded_cond62(r) is None
    state, steps, rec = override_recorded(r, [0.9]*54, [0.8]*8, False)
    assert state == [0.0]*54 and steps == [0.0]*8
    assert rec["status"] == "invalid" and not any(rec["mask"])


def test_dropout_and_synthetic_preserve_existing_behavior():
    r = row()
    state, steps, rec = override_recorded(r, [0.9]*54, [0.8]*8, True)
    assert state == [0.0]*54 and steps == [0.0]*8
    assert rec["status"] == "dropped"
    s, t, rec = override_recorded({}, [0.9]*54, [0.8]*8, True)
    assert s == [0.9]*54 and t == [0.8]*8 and rec is None


def test_masked_legitimate_zero_and_absent_zero_distinct():
    r = row()
    r["recorded_cond62"][54] = 0.0
    r["recorded_cond62_mask"][55] = False
    r["recorded_cond62"][55] = 0.0
    vec, mask = recorded_cond62(r)
    assert vec[54:56] == [0.0, 0.0] and mask[54:56] == [True, False]


def test_actual_full_cond62_model_ab(monkeypatch):
    torch = pytest.importorskip("torch")
    pytest.importorskip("safetensors")
    import zeref_continuation_006 as Z
    from rawrphos.architecture.model import RawrphosConfig, RawrphosLM
    torch.manual_seed(4)
    model = RawrphosLM(RawrphosConfig(vocab_size=32, d_model=32, n_layers=2,
        n_heads=2, max_seq_len=16, state_mode="tri", cond54=True, cond54_direct=True, cond_extra_dim=8))
    with torch.no_grad():
        model.cond_in.weight[:, 54:] = torch.randn_like(model.cond_in.weight[:, 54:]) * .03
    a, b = row(.2), dict(row(.4), input=[2, 3, 4], target=[-100, 5, 6])
    result = Z.recorded_cond62_ab(model, [a, b])
    assert result["status"] == "measured" and result["rows"] == 2
    assert result["real"]["max_logit_delta_vs_zero"] > 0
    assert result["shuffled"]["max_logit_delta_vs_zero"] > 0
    assert result["real"]["mean_pair_nll"] != result["shuffled"]["mean_pair_nll"]
    assert result["zero"]["max_logit_delta_vs_zero"] == 0
    assert result["present_mask_counts"] == [2]*62
    assert result["real"]["greedy_target_cases"] == 2
    assert 0 <= result["real"]["greedy_exact_target_tokens"] <= 2
    assert result["report_only"] and not result["gate_input"]
    assert not result["semantic_copy_claim"]
    one = Z.recorded_cond62_ab(model, [a])
    assert one["status"] == "partial_no_distinct_shuffle" and one["shuffled"] is None
