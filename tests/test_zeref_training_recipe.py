import math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_training_recipe import (CAND_SPECS, DICTIONARY_WEIGHT, GATE_BARS,
    dictionary_receipt, fresh_share, row_fresh_weight,
    growth_dose_receipt, hebbian_lr, is_fresh_source, lr_dose, mix_pull,
    select_candidate, selection_score, simulate)
from zeref_growth_lattice import grow_depth, grow_vocab, manifest_v2

def test_specs_shape_and_first_four_are_gentle():
    assert all(len(s) == 10 for s in CAND_SPECS)
    assert all(s[0] <= 0.6 for s in CAND_SPECS[:4])
    assert CAND_SPECS[0][3] == 15 and CAND_SPECS[0][4] == 0
    # Absorption grid 2026-12-22: proven winner first unchanged, then
    # paired EMA 0.90 and paired dose tolerance arms on the same seed
    # and recipe, then anchor 40 diversity. Bars unchanged.
    assert CAND_SPECS[:4] == [
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.0, False),
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.90, 0.0, True),
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.005, True),
        (0.25, 0.10, 40.0, 14, 0, 16, 20.0, 0.98, 0.0, False),
    ]

def test_fresh_share_math():
    assert abs(fresh_share(42, 10029, 1.0) - 42 / 10029) < 1e-12
    assert fresh_share(42, 10029, 12.0) > 0.04
    # Proof round fresh share was tiny: 12 fresh rows of 10326 at weight 12.
    assert abs(fresh_share(12, 10326, 12.0) - 0.013769363166953529) < 1e-15
    # Marker fix plus landed talk lessons: about 28 fresh rows, weight 20.
    assert abs(fresh_share(28, 10326, 20.0) - 0.05157487566771044) < 1e-15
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
    # Estimate only, and it does not claim a pass: A estimate stays above
    # the unchanged bar, matching the held proof round.
    assert new["chat_a_est"] < 3.435
    assert abs(new["fresh_share"] - 0.05157487566771044) < 1e-15
    assert new["passes_est"] is False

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
        lr_mult, _floor, anchor, chat_pb, pre_pb, _eval, _fresh = spec[:7]
        assert lr_mult <= 0.35
        assert anchor >= 4.0
        assert chat_pb >= 14 and pre_pb == 0
    # Anchor 40 diversity stays in slot 3 while slots 1 and 2 run the
    # paired absorption arms at the proven anchor 20.
    assert [s[2] for s in CAND_SPECS[:4]] == [20.0, 20.0, 20.0, 40.0]

def test_hebbian_dose_scales_with_candidate():
    assert hebbian_lr(5e-5, 5e-5) == 0.0003
    assert abs(hebbian_lr(1.25e-5, 5e-5) - 7.5e-5) < 1e-15
    assert abs(hebbian_lr(0.75e-5, 5e-5) - 4.5e-5) < 1e-15
    # Hotter than base never raises the Hebbian dose.
    assert hebbian_lr(1e-4, 5e-5) == 0.0003


def test_proof_run_50645949095_candidate_table_exact():
    # First-hand scored report: candidate 0 selected, held on A and B,
    # retention passed. Composite charges full retention excess.
    proof = [
        (0, 3.4739525860548017, 4.528332710266113, 3.4739525860548017, 64),
        (1, 3.4759385508298872, 4.6476874351501465, 3.5746259859800333, 192),
        (2, 3.4931188011169434, 4.720226764678955, 3.664345565795898, 208),
        (3, 3.501129438281059, 4.757976531982422, 3.7101059702634807, 224),
    ]
    records = []
    for index, chat_a, retention, composite, _step in proof:
        assert abs(selection_score(chat_a, retention) - composite) < 1e-12
        records.append({"index": index, "chat_a_nll": chat_a,
                        "retention_nll": retention})
    assert select_candidate(records)["index"] == 0
    # Held margins against the unchanged bars, exact.
    assert abs(proof[0][1] - GATE_BARS["chat_a"]
               - 0.1057697663515807) < 1e-12
    assert abs(3.591988112926483 - GATE_BARS["chat_b"]
               - 0.0924065260469917) < 1e-12
    assert abs(GATE_BARS["retention"] - proof[0][2]
               - 0.020667289733887) < 1e-12


def test_anchor_reference_captured_before_wip_resume():
    # Proof round resumed a 315-step WIP in every variant; the anchor must
    # reference the grown approved parent, not the drifted WIP weights.
    src = (Path(__file__).resolve().parents[1]
           / "scripts" / "zeref_continuation_006.py").read_text()
    anchor_at = src.index("anchor=[p.detach().clone() for p in base]")
    wip_at = src.index("model.load_state_dict(w[\"model\"])")
    assert anchor_at < wip_at
    assert '"anchor_reference":"grown_approved_parent_pre_wip"' in src
    # Report recipe receipts come from the selected candidate, not globals.
    assert 'SEL["recipe"]["chat_per_batch"]' in src
    assert 'SEL["recipe"]["fresh_weight"]' in src


def test_growth_dose_parity_numbers():
    # Candidate 0 dose: 0.25x of 5e-5 base. Expanded width and vocab
    # tensors used to take the Hebbian dose 7.5e-5, exactly 6x the
    # 1.25e-5 base dose and unanchored. Parity puts them at 1x, anchored.
    receipt = growth_dose_receipt(1.25e-5, 5e-5)
    assert receipt["group"] == "base_anchored"
    assert receipt["anchored"] is True
    assert receipt["expanded_lr"] == 1.25e-5
    assert abs(receipt["hebbian_lr"] - 7.5e-5) < 1e-15
    assert abs(receipt["dose_ratio_before"] - 6.0) < 1e-12
    assert receipt["dose_ratio_after"] == 1.0
    # Every grid candidate keeps parity; bars are untouched by the fix.
    for spec in CAND_SPECS:
        r = growth_dose_receipt(5e-5 * spec[0], 5e-5)
        assert r["expanded_lr"] == 5e-5 * spec[0]
        assert r["dose_ratio_after"] == 1.0
    assert GATE_BARS == {"chat_a": 3.368182819703221,
                         "chat_b": 3.4995815868794913, "retention": 4.549}


def test_growth_dose_and_rollback_wiring_in_trainer():
    src = (Path(__file__).resolve().parents[1]
           / "scripts" / "zeref_continuation_006.py").read_text()
    # Expanded tensors are asserted into the anchored base group and
    # out of the Hebbian group; only depth blocks join the fresh group.
    assert "expanded_names=sorted" in src
    assert "assert {id(_named[n]) for n in expanded_names}" in src
    assert "id(p) in depth_fresh" in src
    assert "hebb+=[p for p in model.parameters() if id(p) in fresh" not in src
    # Rollback receipt runs before training and fails closed.
    assert "ZEREF_GROWTH_ROLLBACK_RECEIPT=" in src
    assert "growth rollback proof failed" in src
    assert src.index("growth_rollback_receipt(parent_model,model") < \
        src.index("anchor=[p.detach().clone() for p in base]")
    assert "ZEREF_GROWTH_DOSE=" in src
    assert '"growth_rollback_receipts":GROWTH_ROLLBACK_RECEIPTS' in src
    # Train-step rollback receipt and padded Adam moments ride along.
    assert "prove_growth_rollback(parent_model,model" in src
    assert "padded=torch.zeros_like(p)" in src
    assert src.index("prove_growth_rollback(parent_model,model") < \
        src.index('model.load_state_dict(w["model"])')


def test_proof_run_50690530263_candidate_table_exact():
    # First-hand scored report: candidate 2 selected, held on A and B,
    # retention passed. Composite equals A under the retention bar.
    proof = [
        (0, 3.4385146635770796, 4.4930219650268555, 80),
        (1, 3.4388170355558394, 4.391315460205078, 112),
        (2, 3.430515883564949, 4.485371112823486, 144),
    ]
    records = []
    for index, chat_a, retention, _step in proof:
        assert selection_score(chat_a, retention) == chat_a
        records.append({"index": index, "chat_a_nll": chat_a,
                        "retention_nll": retention})
    assert select_candidate(records)["index"] == 2
    assert abs(proof[2][1] - GATE_BARS["chat_a"]
               - 0.062333063861728) < 1e-12
    assert abs(3.558711066246033 - GATE_BARS["chat_b"]
               - 0.059129479366553) < 1e-12
    assert abs(GATE_BARS["retention"] - proof[2][2]
               - 0.063628887176514) < 1e-12
    # Anchor 4 to 20 at fixed dose: retention gain, A nearly flat.
    assert abs((proof[0][2] - proof[1][2]) - 0.1017065048217775) < 1e-12
    assert abs((proof[1][1] - proof[0][1]) - 0.0003023719787598) < 1e-12
    # Fresh share in that round: 60 rows of 10374 at weight 20.
    assert abs(fresh_share(60, 10374, 20.0) - 0.10422094841063054) < 1e-15


def test_grow_body_wiring_in_trainer_and_workflow():
    root = Path(__file__).resolve().parents[1]
    src = (root / "scripts" / "zeref_continuation_006.py").read_text()
    wf = (root / ".github" / "workflows"
          / "zeref-continuous-learning-006.yml").read_text()
    assert 'GROW_BODY=int(os.environ.get("ZEREF_GROW_BODY","0"))' in src
    assert "model,_fb=grow_body(model,GROW_BODY)" in src
    assert "hebbian_expanded_names=body_names" in src
    assert "grow_body_function_preserving" in src
    assert "grow_body:" in wf
    assert "ZEREF_GROW_BODY: ${{ inputs.grow_body || '0' }}" in wf
    assert "ZEREF_GROW_VOCAB ZEREF_GROW_BODY ZEREF_GROWTH_WIP_IN" in wf


def test_dictionary_rows_get_bounded_weight():
    # Exposure fix 2026-12-23: dictionary slice rows were weight 1,
    # about 146 rows in a 10374 pool, roughly 20 draws a round. Bounded
    # weight 3.0 matches the fresh tranche cap and never takes the
    # full fresh weight 20 reserved for TAUGHT rows.
    row = {"source": "zeref-dictionary-shelf", "user": "What does anchor mean?"}
    assert DICTIONARY_WEIGHT == 3.0
    assert row_fresh_weight(row, 20.0) == 3.0
    assert row_fresh_weight({"source": "zeref-talk-teacher"}, 20.0) == 20.0
    assert row_fresh_weight({"source": "dolly-15k-cc-by-sa-3.0"}, 20.0) == 1.0
    receipt = dictionary_receipt([row, row, {"source": "chat"}])
    assert receipt == {"dictionary_rows": 2, "dictionary_weight": 3.0,
                       "dictionary_source": "zeref-dictionary-shelf"}
