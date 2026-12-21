"""Width/vocab growth wired into RawrphosLM (2026-12-20): function
preserving expansion, manifest v2 shapes, ceilings None. Fixture-size
model; the training lane applies the same functions behind env flags
defaulting off, same gate bars decide promotion."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "models" / "rawrphos"))
sys.path.insert(0, str(ROOT / "scripts"))

import pytest  # noqa: E402
torch = pytest.importorskip('torch')
from rawrphos.architecture.model import (  # noqa: E402
    RawrphosConfig, RawrphosLM, checkpoint_sha256, grow_depth,
    growth_rollback_receipt, grow_vocab, grow_width, rollback_growth)
import zeref_growth_lattice as lattice  # noqa: E402


def _model():
    torch.manual_seed(7)
    cfg = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4, n_layers=2,
                         max_seq_len=64)
    return RawrphosLM(cfg).eval()


def _logits(model):
    ids = torch.tensor([[1, 5, 9, 3, 7]])
    with torch.no_grad():
        return model(ids)["logits"]


def test_grow_width_identical_logits_and_fresh_ids():
    model = _model()
    before = _logits(model)
    grown, fresh = grow_width(model, add_hidden=16)
    assert grown.config.ffn_hidden == int(32 * ((1 + 5 ** .5) / 2)) + 16
    assert torch.allclose(before, _logits(grown), atol=1e-6)
    assert grown.parameter_count() > model.parameter_count()
    assert fresh  # expanded FFN tensors, anchored base group (dose parity)
    # Repeatable: grow again, still identical, no ceiling.
    grown2, _ = grow_width(grown, add_hidden=16)
    assert torch.allclose(before, _logits(grown2), atol=1e-6)


def test_grow_vocab_old_logits_identical_new_rows_zero():
    model = _model()
    before = _logits(model)
    grown, fresh = grow_vocab(model, add=32)
    after = _logits(grown)
    assert grown.config.vocab_size == 96
    assert torch.allclose(before, after[:, :, :64], atol=1e-6)
    assert torch.allclose(after[:, :, 64:], torch.zeros_like(after[:, :, 64:]))
    assert fresh
    grown2, _ = grow_vocab(grown, add=32)
    assert grown2.config.vocab_size == 128
    assert torch.allclose(before, _logits(grown2)[:, :, :64], atol=1e-6)


def test_default_config_bytes_unchanged_without_growth():
    cfg = RawrphosConfig()
    assert "ffn_hidden" not in cfg.to_dict()


def test_manifest_v2_from_real_shapes_ceilings_none():
    model = _model()
    grown, _ = grow_width(model, add_hidden=8)
    grown, _ = grow_vocab(grown, add=16)
    manifest = lattice.manifest_v2_from_shapes(
        {k: list(v.shape) for k, v in grown.state_dict().items()},
        grown.config.to_dict(), parent_sha256="parent")
    assert manifest["schema"] == "zeref-checkpoint-manifest/v2"
    assert manifest["parameter_count"] == grown.parameter_count()
    assert manifest["max_parameters"] is None
    assert manifest["max_width"] is None
    assert manifest["max_vocab"] is None
    assert manifest["lifetime_ceiling"] is None
    assert manifest["shapes"]["token.weight"] == [80, 32]


def test_expanded_tensors_stay_anchored_base_not_hebbian():
    # Dose parity: expanded tensors carry the approved parent slice, so
    # they belong to the anchored base group, never the Hebbian group
    # whose dose was 6x candidate LR and unanchored.
    torch.manual_seed(7)
    cfg = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4, n_layers=2,
                         max_seq_len=64, hebbian=True)
    model = RawrphosLM(cfg).eval()
    grown, width_ids = grow_width(model, add_hidden=16)
    grown, vocab_ids = grow_vocab(grown, add=32)
    expanded = width_ids | vocab_ids
    base_ids = {id(p) for p in grown.base_parameters()}
    hebb_ids = {id(p) for p in grown.hebbian_parameters()}
    assert expanded and expanded <= base_ids
    assert not expanded & hebb_ids


def test_growth_rollback_receipt_hash_and_function():
    model = _model()
    grown, _ = grow_width(model, add_hidden=16)
    grown, _ = grow_vocab(grown, add=32)
    receipt = growth_rollback_receipt(
        model, grown, torch.tensor([[1, 5, 9, 3, 7]]))
    assert receipt["schema"] == "zeref-growth-rollback-receipt/v1"
    assert receipt["hash_verified"] is True
    assert receipt["rolled_back_checkpoint_sha256"] == \
        receipt["parent_checkpoint_sha256"] == checkpoint_sha256(model)
    assert receipt["grown_checkpoint_sha256"] != receipt["parent_checkpoint_sha256"]
    assert receipt["function_preserving"] is True
    assert receipt["max_abs_logit_diff"] <= 1e-6
    assert receipt["grown_parameters"] > receipt["parent_parameters"]
    assert receipt["rolled_back_parameters"] == receipt["parent_parameters"]
    rolled = rollback_growth(grown, model.config)
    for name, tensor in model.state_dict().items():
        assert torch.equal(rolled.state_dict()[name], tensor), name


def test_growth_rollback_receipt_depth_and_tamper_detection():
    model = _model()
    grown, _ = grow_depth(model, add=1)
    grown, _ = grow_width(grown, add_hidden=8)
    receipt = growth_rollback_receipt(
        model, grown, torch.tensor([[1, 5, 9, 3, 7]]))
    assert receipt["hash_verified"] is True
    assert receipt["function_preserving"] is True
    # Tampering with the parent slice inside an expanded tensor must
    # break the hash proof, never pass as a clean rollback.
    with torch.no_grad():
        grown.token.weight[0, 0] += 1.0
    tampered = growth_rollback_receipt(
        model, grown, torch.tensor([[1, 5, 9, 3, 7]]))
    assert tampered["hash_verified"] is False
    assert tampered["function_preserving"] is False
