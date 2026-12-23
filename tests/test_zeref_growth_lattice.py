import math, random, sys
sys.path.insert(0, "scripts")
from zeref_growth_lattice import *

def fixture():
    rng = random.Random(7)
    cfg = {"vocab_size": 8, "d_model": 4, "hidden": 6, "n_layers": 2}
    def mat(r, c): return [[rng.uniform(-0.5, 0.5) for _ in range(c)] for _ in range(r)]
    state = {"embedding": mat(8, 4), "head": mat(8, 4), "head_bias": [0.0]*8}
    for i in range(2):
        state[f"blocks.{i}.win"] = mat(4, 6); state[f"blocks.{i}.bin"] = [0.0]*6
        state[f"blocks.{i}.wout"] = mat(6, 4); state[f"blocks.{i}.bout"] = [0.0]*4
    return state, cfg

def test_expansion_preserves_outputs_and_grows():
    state, cfg = fixture()
    x0, logits0 = forward(state, cfg, 3)
    n0 = count_parameters(state)
    s1, c1 = grow_depth(state, cfg, add=2)
    s2, c2 = grow_width(s1, c1, add_hidden=8)
    s3, c3 = grow_vocab(s2, c2, add=16)
    x1, logits1 = forward(s3, c3, 3)
    assert max(abs(a-b) for a, b in zip(x0, x1)) < 1e-12
    assert max(abs(a-b) for a, b in zip(logits0, logits1[:8])) < 1e-12
    assert count_parameters(s3) > n0
    assert all(abs(v) <= 1.0 for v in x1)  # bounded resident state
    manifest = manifest_v2(s3, c3)
    assert manifest["parameter_count"] == count_parameters(s3)
    assert manifest["max_parameters"] is None and manifest["max_layers"] is None
    assert manifest["max_width"] is None and manifest["max_vocab"] is None
    print("params", n0, "->", count_parameters(s3))

def test_repeated_growth_no_lifetime_ceiling():
    state, cfg = fixture()
    counts = [count_parameters(state)]
    for _ in range(10):
        state, cfg = grow_depth(state, cfg, add=1)
        state, cfg = grow_width(state, cfg, add_hidden=4)
        counts.append(count_parameters(state))
    assert counts == sorted(counts) and counts[-1] > counts[0] * 3
    x, logits = forward(state, cfg, 1)
    assert all(math.isfinite(v) for v in logits[:8])

def test_trigger_rate_limit_not_lifetime():
    receipts = [{"novelty": 0.1, "confusion": 0.8, "accepted": False}] * 4
    decision = decide_expansion(receipts, expansions_in_window=0)
    assert decision["expand"] and decision["lifetime_ceiling"] is None
    assert not decide_expansion(receipts, expansions_in_window=2)["expand"]
    assert decide_expansion([{"accepted": True}, {"accepted": True}])["expand"]

def test_gate_rejects_bad_expanded_candidate():
    bars = {"chat_a_nll": 3.368, "chat_b_nll": 3.500, "retention_nll": 4.549}
    good = gate_expanded({"chat_a_nll": 3.40}, {"chat_a_nll": 3.30, "chat_b_nll": 3.45, "retention_nll": 4.40}, bars)
    bad = gate_expanded({"chat_a_nll": 3.40}, {"chat_a_nll": 3.48, "chat_b_nll": 3.58, "retention_nll": 5.06}, bars)
    assert good["accepted"] and not bad["accepted"] and len(bad["failures"]) == 3

def test_rollback_restores_hash_and_cold_spill_deletes_nothing():
    state, cfg = fixture()
    bundle = rollback_bundle(state, cfg)
    grown, _ = grow_depth(state, cfg, add=3)
    restored, _ = restore_rollback(bundle)
    assert canonical_sha256(restored) == bundle["manifest"]["state_sha256"]
    hot = {f"w{i}": i for i in range(300)}
    keep, cold = cold_spill(hot, 256)
    assert len(keep) == 256 and len(cold["entries"]) == 44
    assert restore_cold(keep, cold) == hot
    bonds = grow_hebbian([[0.5, 0.1], [0.1, 0.5]], add=2)
    assert len(bonds) == 4 and bonds[0][:2] == [0.5, 0.1] and bonds[3] == [0.0]*4

def test_grow_state_vector_past_42_body_slots():
    state = [0.01 * i for i in range(54)]
    grown = grow_state_vector(state, add=8)
    assert len(grown) == 62 and grown[:54] == state and grown[54:] == [0.0] * 8
    grown2 = grow_state_vector(grown, add=64)
    assert len(grown2) == 126 and grown2[:62] == grown
    manifest = manifest_v2_from_shapes({"w": [2, 2]}, {"state_dim": 62})
    assert manifest["max_state_dim"] is None
    try:
        grow_state_vector([0.0] * 53)
        raise AssertionError("short state must fail closed")
    except ValueError:
        pass
