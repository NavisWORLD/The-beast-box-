#!/usr/bin/env python3
"""End-to-end growth rollback receipt: grow, train one parity-dose step,
roll back to the parent exact hash and exact logits.

Fail-closed: any hash mismatch, logit drift at growth, dead expanded
slice, or rollback mismatch raises, so a growth round that cannot prove
rollback never trains. Gate bars unchanged; set B never selects;
promotion still needs the gate plus Cory veto. No QPU, no Azure.
"""
from __future__ import annotations

import copy
import hashlib

import torch

from zeref_growth_lattice import manifest_v2_from_shapes
from zeref_training_recipe import GATE_BARS, expanded_lr, growth_dose_receipt

SCHEMA = "zeref-growth-train-rollback-receipt/v1"
PROBE_IDS = [[1, 5, 9, 3, 7]]
# Growth is function preserving in exact arithmetic (zero-init slices),
# but float32 matmul reduction order changes when shapes grow, so the
# grown logits differ from the parent by rounding noise at real scale.
# Measured 2026-12-21, growth run 50896553717 (grow_width 32,
# grow_vocab 64, grow_body 8 on the real parent, ffn_hidden 414 to 446,
# body_dim 42 to 50): max old-vocab logit diff 7.62939453125e-06 on
# every candidate, which killed the round at the old 1e-6 bound before
# any candidate trained. 5e-5 covers that rounding with headroom and
# stays orders of magnitude below a real function change. This is a
# proof tolerance only: gate bars unchanged, set B never selects, and
# rollback to the parent hash and logits below stays exact (0.0).
GROWTH_LOGIT_TOLERANCE = 5e-5


def tensor_state_sha256(state):
    """Canonical hash over name, shape, dtype and raw bytes per tensor."""
    h = hashlib.sha256()
    for name in sorted(state):
        t = state[name].detach().cpu().contiguous()
        h.update(name.encode())
        h.update(str(list(t.shape)).encode())
        h.update(str(t.dtype).encode())
        h.update(t.numpy().tobytes())
    return h.hexdigest()


def rollback_bundle(model):
    state = {k: v.detach().clone() for k, v in model.state_dict().items()}
    return {"schema": "zeref-rollback-bundle/v2",
            "config": model.config.to_dict(),
            "state": state,
            "state_sha256": tensor_state_sha256(state)}


def restore_rollback(model, bundle):
    """Restore a bundle into a parent-shaped model, hash-verified both
    before the load (bundle integrity) and after (exact parent state)."""
    if tensor_state_sha256(bundle["state"]) != bundle["state_sha256"]:
        raise ValueError("rollback bundle hash mismatch, refusing restore")
    model.load_state_dict(copy.deepcopy(bundle["state"]))
    if tensor_state_sha256(model.state_dict()) != bundle["state_sha256"]:
        raise ValueError("rollback restore hash mismatch, refusing")
    return model


def _logits(model, probe):
    model.eval()
    with torch.no_grad():
        return model(probe)["logits"]


def prove_growth_rollback(parent, grown, candidate_lr, base_lr,
                          hebbian_lr_value=0.0003, anchor_mult=20.0,
                          anchor_coeff=0.5, expanded_names=(),
                          hebbian_expanded_names=(), probe_ids=None):
    """Prove parity-dose training on the grown model still rolls back
    to the parent exactly. Returns the receipt dict; raises on failure.
    The training step runs on a copy; parent and grown are untouched."""
    probe = torch.tensor(probe_ids or PROBE_IDS, dtype=torch.long)
    parent_hash = tensor_state_sha256(parent.state_dict())
    parent_logits = _logits(parent, probe)
    grown_logits = _logits(grown, probe)
    old_vocab = min(parent_logits.shape[-1], grown_logits.shape[-1])
    growth_logit_diff = float(
        (parent_logits[..., :old_vocab]
         - grown_logits[..., :old_vocab]).abs().max())
    if growth_logit_diff > GROWTH_LOGIT_TOLERANCE:
        raise ValueError(
            f"growth changed logits: {growth_logit_diff} "
            f"> tolerance {GROWTH_LOGIT_TOLERANCE}")

    manifest = manifest_v2_from_shapes(
        {k: list(v.shape) for k, v in grown.state_dict().items()},
        grown.config.to_dict(), parent_sha256=parent_hash)
    if manifest["parameter_count"] != grown.parameter_count():
        raise ValueError("manifest v2 count mismatch vs grown shapes")

    # One real training step on a copy, at dose parity: expanded tensors
    # ride the base group at candidate LR with the same anchor_mult.
    work = copy.deepcopy(grown)
    work.train()
    base = work.base_parameters()
    hebb = work.hebbian_parameters()
    anchor = [p.detach().clone() for p in base]
    named = dict(work.named_parameters())
    expanded = [named[n] for n in expanded_names]
    base_ids = {id(p) for p in base}
    if any(id(p) not in base_ids for p in expanded):
        raise ValueError("expanded tensor outside anchored base group")
    # Body-expanded tensors keep the Hebbian group they had pre-growth.
    hebb_ids = {id(p) for p in hebb}
    hebb_expanded = [named[n] for n in hebbian_expanded_names]
    if any(id(p) not in hebb_ids for p in hebb_expanded):
        raise ValueError("body expanded tensor outside Hebbian group")
    all_expanded_names = list(expanded_names) + list(hebbian_expanded_names)
    before = {n: named[n].detach().clone() for n in all_expanded_names}
    groups = [{"params": base, "lr": expanded_lr(candidate_lr)}]
    if hebb:
        from zeref_training_recipe import hebbian_lr
        groups.append({"params": hebb,
                       "lr": hebbian_lr(candidate_lr, base_lr,
                                        hebbian_lr_value)})
    opt = torch.optim.AdamW(groups, weight_decay=0.01)
    out = work(probe, targets=probe)
    drift = sum(((p - a) ** 2).sum() for p, a in zip(base, anchor))
    loss = out["loss"] + anchor_coeff * anchor_mult * drift
    loss.backward()
    torch.nn.utils.clip_grad_norm_(work.parameters(), 1.0,
                                   error_if_nonfinite=True)
    opt.step()
    trained_hash = tensor_state_sha256(work.state_dict())
    if trained_hash == tensor_state_sha256(grown.state_dict()):
        raise ValueError("parity training step moved nothing")
    expanded_movement = float(sum(
        (named[n].detach() - before[n]).abs().sum()
        for n in all_expanded_names)) if all_expanded_names else 0.0
    if all_expanded_names and expanded_movement <= 0.0:
        raise ValueError("expanded slice is dead: zero movement in one step")

    # Rollback: zero a parent-shaped copy first so the restore has to
    # actually rebuild the parent, then verify hash and logits exactly.
    bundle = rollback_bundle(parent)
    restored = copy.deepcopy(parent)
    with torch.no_grad():
        for p in restored.parameters():
            p.zero_()
    restore_rollback(restored, bundle)
    restored_hash = tensor_state_sha256(restored.state_dict())
    restored_logits = _logits(restored, probe)
    rollback_logit_diff = float(
        (parent_logits - restored_logits).abs().max())
    if restored_hash != parent_hash or rollback_logit_diff != 0.0:
        raise ValueError("rollback is not exact parent hash and logits")

    return {"schema": SCHEMA,
            "parent_state_sha256": parent_hash,
            "grown_state_sha256": tensor_state_sha256(grown.state_dict()),
            "trained_state_sha256": trained_hash,
            "rollback_state_sha256": restored_hash,
            "rollback_exact_hash": restored_hash == parent_hash,
            "growth_old_vocab_logit_max_diff": growth_logit_diff,
            "growth_logit_tolerance": GROWTH_LOGIT_TOLERANCE,
            "rollback_logit_max_diff": rollback_logit_diff,
            "expanded_movement_one_step": expanded_movement,
            "expanded_names": list(expanded_names),
            "hebbian_expanded_names": list(hebbian_expanded_names),
            "dose": growth_dose_receipt(
                candidate_lr, base_lr, hebbian_lr_value,
                anchor_mult=anchor_mult,
                expanded_tensors=len(expanded_names),
                expanded_scalars=sum(named[n].numel()
                                     for n in expanded_names)),
            "manifest_v2": {"schema": manifest["schema"],
                            "manifest_sha256": manifest["manifest_sha256"],
                            "parameter_count": manifest["parameter_count"],
                            "parent_parameter_count":
                                parent.parameter_count(),
                            "shapes": {n: manifest["shapes"][n]
                                       for n in all_expanded_names},
                            "max_width": manifest["max_width"],
                            "max_vocab": manifest["max_vocab"],
                            "body_dim": manifest["body_dim"],
                            "max_body_dim": manifest["max_body_dim"],
                            "lifetime_ceiling":
                                manifest["lifetime_ceiling"]},
            "gate_bars": dict(GATE_BARS),
            "set_b_selects": False,
            "promotion": "gate plus Cory veto, unchanged"}
