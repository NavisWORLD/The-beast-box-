"""Growable Trinity body past 42 slots (2026-12-21): default 42 exact,
function preserving growth on candidate copies, hash verified rollback,
ceilings None, new slots DERIVED never MEASURED. Fixture size model;
gate bars unchanged, pin checkpoint never widened in place."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models" / "rawrphos"))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest  # noqa: E402
torch = pytest.importorskip('torch')
from rawrphos.architecture.model import (  # noqa: E402
    RawrphosConfig, RawrphosLM, body_slot_sources, checkpoint_sha256,
    grow_body, grow_depth, grow_vocab, grow_width,
    growth_rollback_receipt, rollback_growth, upgrade_to_cond54,
    upgrade_to_cond54_direct, upgrade_to_hebbian, upgrade_to_trinity)
import zeref_growth_lattice as lattice  # noqa: E402


def _model(**kw):
    torch.manual_seed(11)
    cfg = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4, n_layers=3,
                         max_seq_len=64, **kw)
    model = RawrphosLM(cfg)
    model = upgrade_to_hebbian(upgrade_to_trinity(model))
    model = upgrade_to_cond54_direct(upgrade_to_cond54(model))
    return model.eval()


def _ids():
    return torch.tensor([[1, 5, 9, 3, 7, 2]])


def _logits(model, **kw):
    with torch.no_grad():
        return model(_ids(), **kw)["logits"]


def test_default_42_config_bytes_and_shapes_unchanged():
    cfg = RawrphosConfig()
    assert cfg.body_dim == 42
    assert "body_dim" not in cfg.to_dict()
    model = _model()
    assert "body_dim" not in model.config.to_dict()
    shapes = {k: list(v.shape) for k, v in model.state_dict().items()}
    assert shapes["state_init42.weight"] == [42, 32]
    assert shapes["state_init42.bias"] == [42]
    assert shapes["blocks.0.transition.g42"] == [42]
    assert shapes["blocks.0.transition.drive.weight"] == [42, 32]
    assert shapes["blocks.0.transition.C.weight"] == [42, 42]
    assert shapes["blocks.0.transition.m42_12.weight"] == [12, 42]
    assert shapes["blocks.0.transition.m12_42.weight"] == [42, 12]
    assert shapes["cond_gain"] == [54]
    assert shapes["cond_in.weight"] == [32, 54]
    assert model.state_width == 54
    out = model(_ids(), use_cache=True)
    assert out["past_key_values"][0]["state"].shape[-1] == 54
    # Same seed rebuild is byte identical at the default body.
    assert checkpoint_sha256(_model()) == checkpoint_sha256(model)
    # Strict loading still refuses a grown shape into a default model.
    grown, _ = grow_body(model, add=4)
    with pytest.raises(RuntimeError):
        _model().load_state_dict(grown.state_dict(), strict=True)


def test_grow_body_shapes_params_and_parent_untouched():
    model = _model()
    parent_sha = checkpoint_sha256(model)
    grown, fresh = grow_body(model, add=8)
    assert grown.config.body_dim == 50
    assert grown.config.to_dict()["body_dim"] == 50
    shapes = {k: list(v.shape) for k, v in grown.state_dict().items()}
    assert shapes["state_init42.weight"] == [50, 32]
    assert shapes["blocks.1.transition.C.weight"] == [50, 50]
    assert shapes["blocks.1.transition.m42_12.weight"] == [12, 50]
    assert shapes["blocks.1.transition.m12_42.weight"] == [50, 12]
    assert shapes["cond_gain"] == [62]
    assert shapes["cond_in.weight"] == [32, 62]
    assert grown.state_width == 62
    assert grown.parameter_count() > model.parameter_count()
    assert fresh
    # Candidate copy only: the parent is not mutated by growth.
    assert checkpoint_sha256(model) == parent_sha
    assert model.config.body_dim == 42


def test_grow_body_identical_outputs_within_1e_12_and_repeatable():
    model = _model().double().eval()
    before = _logits(model)
    grown, _ = grow_body(model, add=8)
    grown = grown.eval()
    diff = float((before - _logits(grown)).abs().max())
    assert diff <= 1e-12, diff
    # Repeatable with no cap: grow far past 42, still identical.
    for add in (64, 128, 256):
        grown, _ = grow_body(grown, add=add)
        grown = grown.eval()
        diff = float((before - _logits(grown)).abs().max())
        assert diff <= 1e-12, (add, diff)
    assert grown.config.body_dim == 42 + 8 + 64 + 128 + 256
    out = grown(_ids(), use_cache=True)
    assert out["past_key_values"][0]["state"].shape[-1] == 12 + 498


def test_grow_body_zero_state_slices_and_deterministic_output_columns():
    model = _model()
    grown, _ = grow_body(model, add=8)
    sd = grown.state_dict()
    assert torch.equal(sd["state_init42.weight"][42:], torch.zeros(8, 32))
    assert torch.equal(sd["state_init42.bias"][42:], torch.zeros(8))
    assert torch.equal(sd["blocks.0.transition.drive.weight"][42:],
                       torch.zeros(8, 32))
    assert torch.equal(sd["blocks.0.transition.C.weight"][42:, :],
                       torch.zeros(8, 50))
    assert torch.equal(sd["blocks.0.transition.m12_42.weight"][42:],
                       torch.zeros(8, 12))
    assert torch.equal(sd["cond_gain"][54:], torch.zeros(8))
    assert torch.equal(sd["cond_in.weight"][:, 54:], torch.zeros(32, 8))
    assert torch.equal(sd["blocks.0.transition.g42"][42:],
                       torch.full((8,), 0.05))
    # Output columns reading the new slots are small, deterministic and
    # nonzero, so gradient can wake the slots (zero times zero saddle).
    assert sd["blocks.0.transition.m42_12.weight"][:, 42:].abs().max() > 0
    assert sd["blocks.0.transition.C.weight"][:42, 42:].abs().max() > 0
    again, _ = grow_body(model, add=8)
    assert checkpoint_sha256(again) == checkpoint_sha256(grown)


def test_grown_slots_wake_under_gradient():
    model = _model()
    grown, _ = grow_body(model, add=8)
    grown.train()
    ids = _ids()
    grown(ids, targets=ids)["loss"].backward()
    named = dict(grown.named_parameters())
    assert named["state_init42.weight"].grad[42:].abs().max() > 0
    assert named["blocks.0.transition.drive.weight"].grad[42:].abs().max() > 0


def test_grow_body_rollback_exact_and_receipt_sources():
    model = _model().double().eval()
    grown, _ = grow_body(model, add=8)
    receipt = growth_rollback_receipt(model, grown, _ids(), tol=1e-12)
    assert receipt["hash_verified"] is True
    assert receipt["rolled_back_checkpoint_sha256"] == \
        receipt["parent_checkpoint_sha256"] == checkpoint_sha256(model)
    assert receipt["function_preserving"] is True
    assert receipt["max_abs_logit_diff"] <= 1e-12
    assert receipt["parent_body_dim"] == 42
    assert receipt["grown_body_dim"] == 50
    assert receipt["max_body_dim"] is None
    assert receipt["lifetime_ceiling"] is None
    assert receipt["grown_parameters"] > receipt["parent_parameters"]
    sources = receipt["new_body_slot_sources"]
    assert len(sources) == 8
    assert [s["body_slot"] for s in sources] == list(range(42, 50))
    assert [s["state_slot"] for s in sources] == list(range(54, 62))
    assert all(s["source"] == "DERIVED" for s in sources)
    assert all(s["measured"] is False for s in sources)
    assert body_slot_sources(42, 50) == sources
    rolled = rollback_growth(grown, model.config)
    for name, tensor in model.state_dict().items():
        assert torch.equal(rolled.state_dict()[name], tensor), name


def test_rollback_combines_body_width_vocab_depth():
    model = _model()
    grown, _ = grow_body(model, add=8)
    grown, _ = grow_width(grown, add_hidden=8)
    grown, _ = grow_vocab(grown, add=16)
    grown, _ = grow_depth(grown, add=1)
    receipt = growth_rollback_receipt(model, grown, _ids())
    assert receipt["hash_verified"] is True
    assert receipt["function_preserving"] is True
    assert receipt["grown_body_dim"] == 50


def test_tamper_and_invalid_growth_fail_closed():
    model = _model()
    grown, _ = grow_body(model, add=8)
    with torch.no_grad():
        grown.state_init42.weight[0, 0] += 1.0
    receipt = growth_rollback_receipt(model, grown, _ids())
    assert receipt["hash_verified"] is False
    assert receipt["function_preserving"] is False
    with pytest.raises(ValueError):
        RawrphosConfig(state_mode="tri", body_dim=41)
    with pytest.raises(ValueError):
        RawrphosConfig(body_dim=50)  # dyn12 cannot carry a grown body
    with pytest.raises(ValueError):
        grow_body(RawrphosLM(RawrphosConfig(vocab_size=64, d_model=32,
                                            n_heads=4)), add=8)
    with pytest.raises(ValueError):
        grow_body(model, add=0)
    other = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4,
                           n_layers=3, max_seq_len=64, state_mode="tri",
                           body_dim=42, dropout=0.1)
    with pytest.raises(ValueError):
        rollback_growth(grown, other)


def test_manifest_records_body_dim_and_ceilings_none():
    model = _model()
    grown, _ = grow_body(model, add=8)
    manifest = lattice.manifest_v2_from_shapes(
        {k: list(v.shape) for k, v in grown.state_dict().items()},
        grown.config.to_dict(), parent_sha256="parent")
    assert manifest["body_dim"] == 50
    assert manifest["max_body_dim"] is None
    assert manifest["max_parameters"] is None
    assert manifest["max_layers"] is None
    assert manifest["max_width"] is None
    assert manifest["max_vocab"] is None
    assert manifest["max_state_dim"] is None
    assert manifest["lifetime_ceiling"] is None
    assert manifest["parameter_count"] == grown.parameter_count()
    assert manifest["shapes"]["blocks.0.transition.C.weight"] == [50, 50]
    default_manifest = lattice.manifest_v2_from_shapes(
        {k: list(v.shape) for k, v in model.state_dict().items()},
        model.config.to_dict())
    assert default_manifest["body_dim"] == 42
    assert default_manifest["max_body_dim"] is None
    json.dumps(manifest)  # receipt data stays serializable


def test_grown_conditioning_and_control_widths():
    model = _model().double().eval()
    grown, _ = grow_body(model, add=8)
    grown = grown.eval()
    cond54 = torch.linspace(-0.5, 0.5, 54, dtype=torch.float64)[None, :]
    cond62 = torch.cat([cond54, torch.zeros(1, 8, dtype=torch.float64)], -1)
    before = _logits(model, condition54=cond54)
    after = _logits(grown, condition54=cond62)
    assert float((before - after).abs().max()) <= 1e-12
    # The old 54 width fails closed on a grown candidate, never truncates.
    with pytest.raises(ValueError):
        grown(_ids(), condition54=cond54)
    control = torch.linspace(-0.2, 0.2, 12, dtype=torch.float64)[None, :]
    before = _logits(model, control_vector=control)
    after = _logits(grown, control_vector=control)
    assert float((before - after).abs().max()) <= 1e-12
    # Cache step parity at the grown width.
    full = _logits(grown)[:, -1]
    first = grown(_ids()[:, :-1], use_cache=True)
    step = grown(_ids()[:, -1:],
                 past_key_values=first["past_key_values"])["logits"][:, -1]
    assert float((full - step).abs().max()) <= 1e-9
