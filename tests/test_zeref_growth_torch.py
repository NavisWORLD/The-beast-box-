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
    grow_body, growth_rollback_receipt, grow_vocab, grow_width,
    rollback_growth, upgrade_to_cond54, upgrade_to_cond54_direct,
    upgrade_to_hebbian, upgrade_to_trinity)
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
    grown, _width_ids = grow_width(model, add_hidden=16)
    grown, _vocab_ids = grow_vocab(grown, add=32)
    # Names, not ids: each grow rebuilds the model, width ids go stale.
    expanded = {id(p) for n, p in grown.named_parameters()
                if ".ffn.0." in n or n.endswith(".ffn.2.weight")
                or n == "token.weight"}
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


def _expanded_names(model):
    return sorted(n for n, _ in model.named_parameters()
                  if ".ffn.0." in n or n.endswith(".ffn.2.weight")
                  or n == "token.weight")


def test_width_new_units_wake_and_stay_function_preserving():
    model = _model()
    before = _logits(model)
    grown, _ = grow_width(model, add_hidden=16)
    assert torch.allclose(before, _logits(grown), atol=1e-6)
    named = dict(grown.named_parameters())
    old = int(32 * ((1 + 5 ** .5) / 2))
    assert named["blocks.0.ffn.0.weight"].detach()[old:].abs().max() > 0
    assert torch.equal(named["blocks.0.ffn.2.weight"].detach()[:, old:],
                       torch.zeros(32, 16))
    again, _ = grow_width(model, add_hidden=16)
    assert torch.equal(named["blocks.0.ffn.0.weight"],
                       dict(again.named_parameters())[
                           "blocks.0.ffn.0.weight"])
    # Rollback still slices the random new rows off exactly.
    rolled = rollback_growth(grown, model.config)
    assert checkpoint_sha256(rolled) == checkpoint_sha256(model)
    ids = torch.tensor([[1, 5, 9, 3, 7]])
    grown.train()
    grown(ids, targets=ids)["loss"].backward()
    # Zero-in plus zero-out was a saddle: both grads were exactly 0.
    assert named["blocks.0.ffn.2.weight"].grad[:, old:].abs().max() > 0


def test_growth_train_step_rollback_receipt_end_to_end():
    from zeref_growth_rollback import prove_growth_rollback
    model = _model()
    grown, _ = grow_width(model, add_hidden=16)
    grown, _ = grow_vocab(grown, add=32)
    receipt = prove_growth_rollback(
        model, grown, candidate_lr=1.25e-5, base_lr=5e-5,
        anchor_mult=20.0, expanded_names=_expanded_names(grown))
    assert receipt["schema"] == "zeref-growth-train-rollback-receipt/v1"
    assert receipt["rollback_exact_hash"] is True
    assert receipt["rollback_state_sha256"] == receipt[
        "parent_state_sha256"]
    assert receipt["rollback_logit_max_diff"] == 0.0
    assert receipt["growth_old_vocab_logit_max_diff"] <= 1e-6  # float sum order, 3e-8 on torch 3.10 CI
    assert receipt["trained_state_sha256"] != receipt["grown_state_sha256"]
    assert receipt["expanded_movement_one_step"] > 0
    assert receipt["dose"]["expanded_lr"] == 1.25e-5
    assert receipt["dose"]["dose_ratio_after"] == 1.0
    assert abs(receipt["dose"]["dose_ratio_before"] - 6.0) < 1e-12
    assert receipt["dose"]["expanded_anchored"] is True
    assert receipt["manifest_v2"]["parameter_count"] == \
        grown.parameter_count() == 20878
    assert receipt["manifest_v2"]["parent_parameter_count"] == 17774
    assert receipt["manifest_v2"]["shapes"]["token.weight"] == [96, 32]
    assert receipt["manifest_v2"]["max_width"] is None
    assert receipt["gate_bars"]["retention"] == 4.549
    assert receipt["set_b_selects"] is False



def test_rollback_bundle_tamper_refused():
    import copy as _copy
    from zeref_growth_rollback import (restore_rollback, rollback_bundle,
                                       tensor_state_sha256)
    model = _model()
    bundle = rollback_bundle(model)
    restored = _copy.deepcopy(model)
    with torch.no_grad():
        for p in restored.parameters():
            p.zero_()
    restore_rollback(restored, bundle)
    assert tensor_state_sha256(restored.state_dict()) == \
        bundle["state_sha256"]
    assert torch.equal(_logits(model), _logits(restored))
    bundle["state"]["token.weight"][0, 0] += 1.0
    with pytest.raises(ValueError, match="hash mismatch"):
        restore_rollback(_copy.deepcopy(model), bundle)


def test_optimizer_moments_pad_across_expansion_not_restart():
    import json as _json
    src = (ROOT / "scripts" / "zeref_continuation_006.py").read_text()
    start = src.index("def map_optimizer_state")
    end = src.index("\ndef extend_optimizer_state")
    ns = {"torch": torch, "json": _json}
    exec(src[start:end], ns)
    model = _model()
    opt = torch.optim.AdamW(model.base_parameters(), lr=1.25e-5)
    ids = torch.tensor([[1, 5, 9, 3, 7]])
    model.train()
    model(ids, targets=ids)["loss"].backward()
    opt.step()
    meta = {"optimizer_group_param_names": [
        [n for n, p in model.named_parameters()
         if id(p) in {id(q) for q in model.base_parameters()}]]}
    grown, _ = grow_width(model, add_hidden=16)
    grown, _ = grow_vocab(grown, add=32)
    groups_now = [grown.base_parameters()]
    sd, log = ns["map_optimizer_state"](
        opt.state_dict(), grown, groups_now, meta, model)
    assert log["layout"] == "saved_names"
    assert log["groups"][0]["fresh"] == 0
    order = [n for n, p in grown.named_parameters()
             if id(p) in {id(q) for q in grown.base_parameters()}]
    token_state = sd["state"][order.index("token.weight")]
    assert list(token_state["exp_avg"].shape) == [96, 32]
    assert torch.equal(token_state["exp_avg"][64:], torch.zeros(32, 32))
    assert token_state["exp_avg"][:64].abs().max() > 0
    opt2 = torch.optim.AdamW([{"params": groups_now[0], "lr": 1.25e-5}])
    opt2.load_state_dict(sd)
    grown(ids, targets=ids)["loss"].backward()
    opt2.step()


def test_grow_body_train_step_rollback_receipt_end_to_end():
    from zeref_growth_rollback import prove_growth_rollback
    torch.manual_seed(11)
    cfg = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4, n_layers=3,
                         max_seq_len=64)
    model = RawrphosLM(cfg)
    model = upgrade_to_hebbian(upgrade_to_trinity(model))
    model = upgrade_to_cond54_direct(upgrade_to_cond54(model))
    model = model.eval()
    before = _logits(model)
    grown, _ = grow_body(model, add=8)
    assert grown.config.body_dim == 50
    # Function preserving at growth: logit diff exactly 0.0.
    assert float((before - _logits(grown)).abs().max()) == 0.0
    body_names = sorted(
        n for n, _p in grown.named_parameters()
        if n.startswith("state_init42.")
        or n in ("cond_gain", "cond_in.weight")
        or any(mark in n for mark in (".transition.g42",
               ".transition.drive.", ".transition.C.",
               ".transition.m42_12.", ".transition.m12_42.")))
    assert body_names
    # Body tensors keep the Hebbian group, never the anchored base.
    hebb_ids = {id(p) for p in grown.hebbian_parameters()}
    base_ids = {id(p) for p in grown.base_parameters()}
    named = dict(grown.named_parameters())
    assert all(id(named[n]) in hebb_ids for n in body_names)
    assert not any(id(named[n]) in base_ids for n in body_names)
    receipt = prove_growth_rollback(
        model, grown, candidate_lr=7.5e-6, base_lr=5e-5,
        anchor_mult=20.0, expanded_names=(),
        hebbian_expanded_names=body_names)
    assert receipt["rollback_exact_hash"] is True
    assert receipt["rollback_logit_max_diff"] == 0.0
    assert receipt["growth_old_vocab_logit_max_diff"] == 0.0
    assert receipt["expanded_movement_one_step"] > 0
    assert receipt["hebbian_expanded_names"] == body_names
    assert receipt["manifest_v2"]["body_dim"] == 50
    assert receipt["manifest_v2"]["max_body_dim"] is None
    assert receipt["gate_bars"]["retention"] == 4.549
    assert receipt["set_b_selects"] is False


def test_combined_width_vocab_body_growth_rollback_receipt():
    # The dispatched growth round applies all three expansions at once
    # (run 50896553717: grow_width 32, grow_vocab 64, grow_body 8).
    # Fixture scale diff stays tiny; the real parent measured
    # 7.62939453125e-06 from float32 reduction reorder, so the proof
    # tolerance must cover that while rollback stays exact.
    from zeref_growth_rollback import (
        GROWTH_LOGIT_TOLERANCE, prove_growth_rollback)
    assert 7.62939453125e-06 < GROWTH_LOGIT_TOLERANCE <= 1e-4
    torch.manual_seed(11)
    cfg = RawrphosConfig(vocab_size=64, d_model=32, n_heads=4, n_layers=3,
                         max_seq_len=64)
    model = RawrphosLM(cfg)
    model = upgrade_to_hebbian(upgrade_to_trinity(model))
    model = upgrade_to_cond54_direct(upgrade_to_cond54(model))
    model = model.eval()
    grown, _ = grow_width(model, add_hidden=32)
    grown, _ = grow_vocab(grown, add=64)
    grown, _ = grow_body(grown, add=8)
    assert grown.config.vocab_size == 128
    assert grown.config.body_dim == 50
    body_names = sorted(
        n for n, _p in grown.named_parameters()
        if n.startswith("state_init42.")
        or n in ("cond_gain", "cond_in.weight")
        or any(mark in n for mark in (".transition.g42",
               ".transition.drive.", ".transition.C.",
               ".transition.m42_12.", ".transition.m12_42.")))
    assert body_names
    # Outer receipt the trainer checks first (continuation_006 line
    # 544): default tolerance must also cover real-scale rounding.
    outer = growth_rollback_receipt(
        model, grown, torch.tensor([[0, 1, 2, 3]]))
    assert outer["hash_verified"] is True
    assert outer["function_preserving"] is True
    assert outer["logit_tolerance"] == GROWTH_LOGIT_TOLERANCE
    assert outer["max_abs_logit_diff"] <= GROWTH_LOGIT_TOLERANCE
    receipt = prove_growth_rollback(
        model, grown, candidate_lr=7.5e-6, base_lr=5e-5,
        anchor_mult=20.0, expanded_names=_expanded_names(grown),
        hebbian_expanded_names=body_names)
    assert receipt["rollback_exact_hash"] is True
    assert receipt["rollback_logit_max_diff"] == 0.0
    assert receipt["growth_old_vocab_logit_max_diff"] <= \
        GROWTH_LOGIT_TOLERANCE
    assert receipt["growth_logit_tolerance"] == GROWTH_LOGIT_TOLERANCE
    assert receipt["expanded_movement_one_step"] > 0
    assert receipt["gate_bars"]["retention"] == 4.549
    assert receipt["set_b_selects"] is False
    # Trainer conditioning boundary (run 50905436732): the spark bank
    # is 54 wide, grown state_width is 62, forward refuses 54.
    # pad_cond_rows zero-pads new body slots, never truncates.
    src = (ROOT / "scripts" / "zeref_continuation_006.py").read_text()
    start = src.index("def pad_cond_rows")
    end = src.index("\ndef cond54_bank")
    ns = {}
    exec(src[start:end], ns)
    pad = ns["pad_cond_rows"]
    row = [0.1] * 54
    padded = pad(grown, [row])
    assert len(padded[0]) == grown.state_width == 62
    assert padded[0][:54] == row and padded[0][54:] == [0.0] * 8
    with pytest.raises(ValueError, match="wider than state_width"):
        pad(grown, [[0.0] * 63])
    ids = torch.tensor([[1, 5, 9, 3, 7]])
    with torch.no_grad():
        cond_logits = grown(
            ids, condition54=torch.tensor(padded))["logits"]
    assert cond_logits.shape[-1] == 128
    assert torch.isfinite(cond_logits).all()


def test_grown_checkpoint_serves_through_engine(tmp_path):
    # Serving boundary for the dispatched growth shape (width 32, vocab
    # 64, body 8): producers emit 54 slots, grown body serves at 62,
    # grown vocab rows past the tokenizer are never sampled.
    from rawrphos.inference.engine import Engine
    from rawrphos.tokenizer.tokenizer import RawrphosTokenizer
    from rawrphos.training.checkpoint import (
        load_checkpoint, rng_state, save_checkpoint)
    tok = RawrphosTokenizer.train(
        ["The little cat sat on a warm mat."] * 10, 300)
    torch.manual_seed(11)
    model = RawrphosLM(RawrphosConfig(
        vocab_size=tok.vocab_size, d_model=32, n_heads=4, n_layers=2,
        max_seq_len=512))
    model = upgrade_to_hebbian(upgrade_to_cond54_direct(
        upgrade_to_cond54(upgrade_to_trinity(model))))
    parent_vocab = model.config.vocab_size
    model, _ = grow_width(model, add_hidden=32)
    model, _ = grow_vocab(model, add=64)
    model, _ = grow_body(model, add=8)
    assert model.config.body_dim == 50 and model.state_width == 62
    path = tmp_path / "grown"
    meta = save_checkpoint(path, model, tok, {
        "training_steps": 50864, "training_tokens": 1,
        "training_seq_len": 8, "release_status": "test-fixture-grown",
        "hardware": {"device": "cpu"}}, {"rng": rng_state()})
    assert meta["tokenizer_vocab_size"] == parent_vocab
    assert meta["unassigned_vocab_rows"] == 64
    assert load_checkpoint(path, load_training_state=False)[
        "model"].config.body_dim == 50
    engine = Engine(path, max_new_tokens=8)
    info = engine.info()
    assert info["body_dim"] == 50 and info["state_width"] == 62
    assert info["unassigned_vocab_rows"] == 64
    producer = [0.1] * 54
    widened = Engine.validate_condition54(producer, 62)
    assert widened[:54] == producer and widened[54:] == [0.0] * 8
    with pytest.raises(ValueError, match="condition54"):
        Engine.validate_condition54([0.0] * 63, 62)
    with pytest.raises(ValueError, match="condition54"):
        Engine.validate_condition54([2.0] * 54, 62)
    for cond in (producer, [0.0] * 62, None):
        text = "".join(engine.tokens(
            "The cat", max_tokens=4, temperature=0, condition54=cond))
        assert isinstance(text, str)
