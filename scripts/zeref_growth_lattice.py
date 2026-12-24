#!/usr/bin/env python3
"""Infinite weight growth lattice for Zeref: bounded resident, unbounded total.

Rate limits yes, lifetime ceilings no. Expansion is function preserving:
new depth blocks have zero output, new width units have zero in and out,
new vocab rows are masked out of the head until trained. Behavior at
expansion time is identical; capacity after expansion is larger.
Gate decides promotion. Pin preserved until earned. Nothing deleted:
hot trims spill to a hash chained cold archive.
Pure python, no torch, so proof tests run anywhere fast.
"""
from __future__ import annotations
import copy, hashlib, json, math

SCHEMA = "zeref-growth-lattice/v1"
MANIFEST_SCHEMA = "zeref-checkpoint-manifest/v2"

def canonical_sha256(value):
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()

def shape_of(tensor):
    shape = []
    node = tensor
    while isinstance(node, list):
        shape.append(len(node))
        node = node[0] if node else 0.0
    return shape

def count_parameters(state):
    """Recompute from tensor shapes, never a config estimate."""
    total = 0
    for tensor in state.values():
        n = 1
        for d in shape_of(tensor):
            n *= d
        total += n
    return total

def manifest_v2(state, config, parent_sha256=None):
    shapes = {name: shape_of(t) for name, t in sorted(state.items())}
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "config": dict(config),
        "shapes": shapes,
        "parameter_count": count_parameters(state),
        "state_sha256": canonical_sha256(state),
        "parent_sha256": parent_sha256,
        "body_dim": int(config.get("body_dim", 42)),
        "max_parameters": None,
        "max_layers": None,
        "max_width": None,
        "max_vocab": None,
        "max_state_dim": None,
        "max_body_dim": None,
        "lifetime_ceiling": None,
    }
    manifest["manifest_sha256"] = canonical_sha256(manifest)
    return manifest

def _zeros(rows, cols):
    return [[0.0] * cols for _ in range(rows)]

def grow_depth(state, config, add=1):
    """Append identity residual blocks. Existing tensors copied exactly."""
    if type(add) is not int or add < 1:
        raise ValueError("grow_depth adds >=1 blocks, no size cap")
    new = copy.deepcopy(state)
    cfg = dict(config)
    d = cfg["d_model"]; hidden = cfg["hidden"]; start = cfg["n_layers"]
    for i in range(start, start + add):
        new[f"blocks.{i}.win"] = _zeros(d, hidden)
        new[f"blocks.{i}.bin"] = [0.0] * hidden
        new[f"blocks.{i}.wout"] = _zeros(hidden, d)  # zero output: identity residual
        new[f"blocks.{i}.bout"] = [0.0] * d
    cfg["n_layers"] = start + add
    return new, cfg

def grow_width(state, config, add_hidden=8):
    """Expand every block hidden dim with zero in/out units: identical outputs."""
    if type(add_hidden) is not int or add_hidden < 1:
        raise ValueError("grow_width adds >=1 hidden units, no size cap")
    new = copy.deepcopy(state)
    cfg = dict(config); d = cfg["d_model"]
    for i in range(cfg["n_layers"]):
        win = new[f"blocks.{i}.win"]
        for row in win:
            row.extend([0.0] * add_hidden)
        new[f"blocks.{i}.bin"].extend([0.0] * add_hidden)
        new[f"blocks.{i}.wout"].extend(_zeros(add_hidden, d))
    cfg["hidden"] = cfg["hidden"] + add_hidden
    return new, cfg

def grow_vocab(state, config, add=16):
    """Append vocab rows masked out of the head until trained. Old logits unchanged."""
    if type(add) is not int or add < 1:
        raise ValueError("grow_vocab adds >=1 rows, no size cap")
    new = copy.deepcopy(state)
    cfg = dict(config); d = cfg["d_model"]
    new["embedding"].extend(_zeros(add, d))
    new["head"].extend(_zeros(add, d))
    new["head_bias"].extend([-1e9] * add)
    cfg["vocab_size"] = cfg["vocab_size"] + add
    return new, cfg

def grow_hebbian(bonds, add=8):
    """Expand Hebbian bond matrix with zero bonds for new units."""
    n = len(bonds)
    new = [list(row) + [0.0] * add for row in bonds]
    new.extend(_zeros(add, n + add))
    return new

def grow_state_vector(state, add=8):
    """Grow the CNS body past its starting 42 slots: append zero slots.

    The 12 core slots and every existing body slot keep their exact
    values and order, so a grown vector splits back to the same core
    and a body whose old slice is unchanged (zero new slots are inert
    until trained). No size cap. New slots are DERIVED zero slots, never
    MEASURED: measured labels belong to fresh real device input only.
    The model side is grow_body in models/rawrphos/architecture/model.py
    (config body_dim, default 42): a grown state reaches the mouth only
    on a candidate copy through the gate, never by silently widening a
    pin checkpoint.
    """
    if type(add) is not int or add < 1:
        raise ValueError("grow_state_vector adds >=1 body slots, no size cap")
    if len(state) < 54:
        raise ValueError("state vector needs at least 54 slots (12 core + 42 body) before growth")
    return list(state) + [0.0] * add

def forward(state, config, token):
    """Tiny residual fixture proving function preservation, bounded state."""
    x = list(state["embedding"][token])
    for i in range(config["n_layers"]):
        win = state[f"blocks.{i}.win"]; bin_ = state[f"blocks.{i}.bin"]
        wout = state[f"blocks.{i}.wout"]; bout = state[f"blocks.{i}.bout"]
        hidden = [math.tanh(sum(x[r] * win[r][c] for r in range(len(x))) + bin_[c])
                  for c in range(len(bin_))]
        x = [x[r] + sum(hidden[c] * wout[c][r] for c in range(len(hidden))) + bout[r]
             for r in range(len(x))]
    x = [math.tanh(v) for v in x]  # bounded resident state, |x| <= 1
    logits = [sum(x[r] * row[r] for r in range(len(x))) + state["head_bias"][i]
              for i, row in enumerate(state["head"])]
    return x, logits

def decide_expansion(receipts, expansions_in_window=0, max_per_window=2):
    """Trigger by receipts. Rate limit per window, no lifetime ceiling."""
    reasons = []
    if receipts:
        novelty = [r["novelty"] for r in receipts if r.get("novelty") is not None]
        confusion = [r["confusion"] for r in receipts if r.get("confusion") is not None]
        if novelty and confusion and sum(novelty)/len(novelty) < 0.2 and sum(confusion)/len(confusion) > 0.5:
            reasons.append("novelty_saturation_with_confusion")
        if confusion and confusion[-1] > 0.7:
            reasons.append("confusion_residual_high")
        accepted = [r for r in receipts if r.get("accepted") is True]
        if len(accepted) >= 2 and receipts[-1].get("accepted") is True:
            reasons.append("candidate_acceptance_streak")
        rejected = [r for r in receipts if r.get("accepted") is False]
        if len(rejected) >= 4 and not accepted:
            reasons.append("plateau_rejections")
    allowed = bool(reasons) and expansions_in_window < max_per_window
    return {"schema": SCHEMA, "expand": allowed, "reasons": reasons,
            "rate_limit_per_window": max_per_window,
            "expansions_in_window": expansions_in_window,
            "lifetime_ceiling": None}

def gate_expanded(parent_metrics, candidate_metrics, bars):
    """Same bars as parent. Expanded candidate earns promotion or is rejected."""
    failures = []
    for key, bar in bars.items():
        value = candidate_metrics.get(key)
        if value is None or value > bar:
            failures.append(key)
    return {"accepted": not failures, "failures": failures,
            "parent": dict(parent_metrics), "candidate": dict(candidate_metrics),
            "bars": dict(bars)}

def rollback_bundle(state, config):
    manifest = manifest_v2(state, config)
    return {"schema": "zeref-rollback-bundle/v1", "manifest": manifest,
            "state": copy.deepcopy(state), "config": dict(config)}

def restore_rollback(bundle):
    state = copy.deepcopy(bundle["state"]); config = dict(bundle["config"])
    if canonical_sha256(state) != bundle["manifest"]["state_sha256"]:
        raise ValueError("rollback state hash mismatch, refusing restore")
    return state, config

def cold_spill(hot, limit, cold=None):
    """Hot trim spills to hash chained cold archive. Nothing deleted."""
    cold = copy.deepcopy(cold) if cold else {"entries": {}, "chain": []}
    ranked = sorted(hot.items(), key=lambda kv: (-kv[1], kv[0]))
    keep = dict(ranked[:limit]); spilled = dict(ranked[limit:])
    for key, value in spilled.items():
        cold["entries"][key] = max(cold["entries"].get(key, 0), value)
    if spilled:
        prev = cold["chain"][-1]["sha256"] if cold["chain"] else "genesis"
        entry = {"prev": prev, "spilled": sorted(spilled)}
        entry["sha256"] = canonical_sha256(entry)
        cold["chain"].append(entry)
    return keep, cold

def restore_cold(hot, cold):
    merged = dict(cold["entries"]); merged.update(hot)
    return merged


def manifest_v2_from_shapes(shapes, config, parent_sha256=None):
    """Manifest v2 from real tensor shapes (torch state_dict shapes ride
    here as lists). Parameter count recomputed from shapes, ceilings None:
    rate limits yes, lifetime ceilings no."""
    clean = {name: [int(d) for d in shape]
             for name, shape in sorted(shapes.items())}
    total = 0
    for shape in clean.values():
        n = 1
        for d in shape:
            n *= d
        total += n
    manifest = {
        "schema": MANIFEST_SCHEMA,
        "config": dict(config),
        "shapes": clean,
        "parameter_count": total,
        "parent_sha256": parent_sha256,
        "body_dim": int(config.get("body_dim", 42)),
        "max_parameters": None,
        "max_layers": None,
        "max_width": None,
        "max_vocab": None,
        "max_state_dim": None,
        "max_body_dim": None,
        "lifetime_ceiling": None,
    }
    manifest["manifest_sha256"] = canonical_sha256(manifest)
    return manifest
