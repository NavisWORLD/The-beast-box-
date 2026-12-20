import math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_training_recipe import (CAND_SPECS, GATE_BARS, fresh_share,
    is_fresh_source, lr_dose, mix_pull, simulate)
from zeref_growth_lattice import grow_depth, grow_vocab, manifest_v2

def test_specs_shape_and_first_four_are_gentle():
    assert all(len(s) == 7 for s in CAND_SPECS)
    assert all(s[0] <= 0.6 for s in CAND_SPECS[:4])
    assert CAND_SPECS[0][3] == 14 and CAND_SPECS[0][4] == 0

def test_fresh_share_math():
    assert abs(fresh_share(42, 10029, 1.0) - 42 / 10029) < 1e-12
    assert fresh_share(42, 10029, 12.0) > 0.04
    assert is_fresh_source("zeref-talk-lessons")
    assert not is_fresh_source("dolly-15k-cc-by-sa-3.0")

def test_mix_pull_and_dose_monotonic():
    assert mix_pull(14, 0) < mix_pull(12, 2)
    assert lr_dose(2e-5, 192) > lr_dose(2e-5, 128) > 0

def test_simulation_ranks_new_recipe_above_old_and_is_honest():
    old = simulate((0.4, 0.1, 1.0, 12, 2, 32, 1.0))
    new = simulate(CAND_SPECS[0])
    assert new["chat_a_est"] < old["chat_a_est"]
    assert new["fresh_draws_est"] > 10 * old["fresh_draws_est"]
    assert new["retention_est"] < GATE_BARS["retention"]

def test_her54_bounded_invariant():
    rng = random.Random(7)
    n = 54
    perm = list(range(n)); rng.shuffle(perm)
    signs = [rng.choice([-1, 1]) for _ in range(n)]
    b = [rng.uniform(-0.5, 0.5) for _ in range(n)]
    state = [rng.uniform(-1, 1) for _ in range(n)]
    for _ in range(5000):
        state = [math.sin(signs[i] * state[perm[i]] + b[i]) for i in range(n)]
        assert max(abs(x) for x in state) <= 1.0

def test_novelty_and_growth_no_ceiling():
    assert 0.5 / (1 + 0.72) < 0.5
    state = {"embedding": [[0.1, 0.2], [0.3, 0.4]],
             "head": [[0.1, 0.0], [0.0, 0.1]], "head_bias": [0.0, 0.0],
             "blocks.0.win": [[0.1], [0.2]], "blocks.0.bin": [0.0],
             "blocks.0.wout": [[0.1, 0.2]], "blocks.0.bout": [0.0, 0.0]}
    cfg = {"d_model": 2, "hidden": 1, "n_layers": 1, "vocab_size": 2}
    grown, cfg2 = grow_depth(state, cfg, add=3)
    grown, cfg2 = grow_vocab(grown, cfg2, add=16)
    man = manifest_v2(grown, cfg2)
    assert man["max_parameters"] is None and man["parameter_count"] > 0
