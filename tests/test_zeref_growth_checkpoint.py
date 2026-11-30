"""Checkpoint growth parity and append-only lineage tests."""
import json
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("safetensors")

from rawrphos.architecture.model import RawrphosConfig, RawrphosLM
from scripts.zeref_growth_checkpoint import (
    TOLERANCE,
    append_lineage,
    create_generation,
    load_latest_generation,
    seed_for_generation,
    verify_lineage,
)

BASE_SHA = "a" * 64


def tiny_model(seed=7):
    torch.manual_seed(seed)
    config = RawrphosConfig(
        vocab_size=64,
        d_model=8,
        n_heads=2,
        n_layers=2,
        max_seq_len=64,
        state_dim=12,
        attention_mode="dyn12",
        gate_init=0.1,
        sigma_init=0.2,
        state_dt=0.1,
        dropout=0.0,
    )
    return RawrphosLM(config).eval()


def test_two_generations_preserve_logits_and_append_hash_chain(tmp_path):
    model = tiny_model()
    initial_params = model.parameter_count()
    chain = []
    parent = BASE_SHA
    for generation in (1, 2):
        grown, receipt = create_generation(model, tmp_path, generation, 1, parent, BASE_SHA)
        assert receipt["parameters"] > receipt["parent_parameters"]
        assert receipt["parity_max_abs"] < TOLERANCE
        assert receipt["max_parameters"] is None
        assert receipt["qc67_seed_source"].endswith("b414724c627300c41b099dcc6853766d08fd27a4")
        chain.append(append_lineage(tmp_path, receipt, chain[-1]["chain_sha256"] if chain else BASE_SHA))
        model = grown
        parent = chain[-1]["checkpoint_sha256"]

    assert model.parameter_count() > initial_params
    verified = verify_lineage(tmp_path, BASE_SHA)
    assert len(verified) == 2
    assert verified[-1]["chain_sha256"] == chain[-1]["chain_sha256"]
    restored = load_latest_generation(verified, tmp_path)
    assert restored.config.n_layers == 4
    assert restored.parameter_count() == model.parameter_count()


def test_unbounded_generation_append_only_ledger(tmp_path):
    model = tiny_model()
    chain = []
    parent = BASE_SHA
    for generation in range(1, 13):
        grown, receipt = create_generation(model, tmp_path, generation, 1, parent, BASE_SHA)
        chain.append(append_lineage(tmp_path, receipt, chain[-1]["chain_sha256"] if chain else BASE_SHA))
        model = grown
        parent = chain[-1]["checkpoint_sha256"]
    assert len(verify_lineage(tmp_path, BASE_SHA)) == 12
    assert model.config.n_layers == 14
    assert model.parameter_count() > 0
    assert chain[-1]["generation"] == 12
    assert chain[-1]["max_parameters"] is None


def test_seed_is_repeatable_and_generation_scoped():
    assert seed_for_generation(BASE_SHA, 1) == seed_for_generation(BASE_SHA, 1)
    assert seed_for_generation(BASE_SHA, 1) != seed_for_generation(BASE_SHA, 2)


def test_tampered_chain_rejected(tmp_path):
    model = tiny_model()
    _, receipt = create_generation(model, tmp_path, 1, 1, BASE_SHA, BASE_SHA)
    append_lineage(tmp_path, receipt, BASE_SHA)
    path = tmp_path / "generations.jsonl"
    value = json.loads(path.read_text())
    value["parameters"] += 1
    path.write_text(json.dumps(value) + "\n")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_lineage(tmp_path, BASE_SHA)



def test_snapshot_tamper_rejected(tmp_path):
    model = tiny_model()
    _, receipt = create_generation(model, tmp_path, 1, 1, BASE_SHA, BASE_SHA)
    append_lineage(tmp_path, receipt, BASE_SHA)
    weights = tmp_path / "generation-00000001" / "model.safetensors"
    weights.write_bytes(weights.read_bytes() + b"tamper")
    with pytest.raises(ValueError, match="snapshot file hash mismatch"):
        verify_lineage(tmp_path, BASE_SHA)

def test_snapshot_is_not_overwritten(tmp_path):
    model = tiny_model()
    create_generation(model, tmp_path, 1, 1, BASE_SHA, BASE_SHA)
    with pytest.raises(FileExistsError):
        create_generation(model, tmp_path, 1, 1, BASE_SHA, BASE_SHA)


def test_growth_module_has_no_em_dash():
    source = Path(__file__).with_name("test_zeref_growth_checkpoint.py").read_text(encoding="utf-8")
    module = Path(__file__).parents[1] / "scripts" / "zeref_growth_checkpoint.py"
    assert chr(0x2014) not in source
    assert chr(0x2014) not in module.read_text(encoding="utf-8")
