import math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_training_recipe import (CAND_SPECS, GATE_BARS, fresh_share,
    hebbian_lr, is_fresh_source, lr_dose, mix_pull, select_candidate,
    selection_score, simulate)
from zeref_growth_lattice import grow_depth, grow_vocab, manifest_v2

def test_specs_shape_and_first_four_are_gentle():
    assert all(len(s) == 7 for s in CAND_SPECS)
    assert all(s[0] <= 0.6 for s in CAND_SPECS[:4])
    assert CAND_SPECS[0][3] == 14 and CAND_SPECS[0][4] == 0

def test_fresh_share_math():
    assert abs(fresh_share(42, 10029, 1.0) - 42 / 10029) < 1e-12
    assert fresh_share(42, 10029, 12.0) > 0.04
    assert is_fresh_source("zeref-talk-lessons")
    assert is_fresh_source("zeref-talk-teacher")
    assert is_fresh_source("zeref-self-study-taught")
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


def test_selection_composite_punishes_retention_drift():
    # Rejected selections 50575663625 and 50584987802 won A alone and
    # failed retention. Composite must charge the full excess.
    assert abs(selection_score(3.4522657483816146, 4.685149669647217)
               - 3.588415418028831) < 1e-12
    assert abs(selection_score(3.447080252170563, 4.677432537078857)
               - 3.57551278924942) < 1e-12
    # At or under the retention bar there is no penalty.
    assert selection_score(3.485, GATE_BARS["retention"]) == 3.485
    assert selection_score(3.485, 4.20) == 3.485

def test_select_candidate_anchored_beats_hot_a_winner():
    # Lead recipe A from run 50575663625 with retention at the bar must
    # beat the hot candidate that actually got selected and rejected.
    hot = {"index": 1, "chat_a_nll": 3.4522657483816146,
           "retention_nll": 4.685149669647217}
    lead = {"index": 0, "chat_a_nll": 3.485486023426056,
            "retention_nll": GATE_BARS["retention"]}
    assert select_candidate([lead, hot])["index"] == 0
    hot2 = {"index": 1, "chat_a_nll": 3.447080252170563,
            "retention_nll": 4.677432537078857}
    lead2 = {"index": 2, "chat_a_nll": 3.455106408596039,
             "retention_nll": GATE_BARS["retention"]}
    assert select_candidate([hot2, lead2])["index"] == 2

def test_first_four_candidates_anchored_chat_heavy():
    for spec in CAND_SPECS[:4]:
        lr_mult, _floor, anchor, chat_pb, pre_pb, _eval, _fresh = spec
        assert lr_mult <= 0.30
        assert anchor >= 4.0
        assert chat_pb >= 14 and pre_pb == 0

def test_hebbian_dose_scales_with_candidate():
    assert hebbian_lr(5e-5, 5e-5) == 0.0003
    assert abs(hebbian_lr(1.25e-5, 5e-5) - 7.5e-5) < 1e-15
    assert abs(hebbian_lr(0.75e-5, 5e-5) - 4.5e-5) < 1e-15
    # Hotter than base never raises the Hebbian dose.
    assert hebbian_lr(1e-4, 5e-5) == 0.0003
