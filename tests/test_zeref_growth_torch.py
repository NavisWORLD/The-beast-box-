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
    RawrphosConfig, RawrphosLM, grow_vocab, grow_width)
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
    assert fresh  # expanded FFN tensors join the fresh optimizer group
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
