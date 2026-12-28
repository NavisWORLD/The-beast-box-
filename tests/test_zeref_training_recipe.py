import math, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from zeref_training_recipe import (CAND_SPECS, DICTIONARY_WEIGHT,
    DOSE_TOLERANCE, GATE_BARS, dictionary_receipt, effective_dose,
    fresh_share, row_fresh_weight, growth_dose_receipt, hebbian_lr,
    is_fresh_source, lr_dose, mix_pull, select_candidate,
    selection_score, simulate, snapshot_replaces_kept)
from zeref_growth_lattice import grow_depth, grow_vocab, manifest_v2

def test_specs_shape_and_first_four_are_gentle():
    assert all(len(s) == 10 for s in CAND_SPECS)
    assert all(s[0] <= 0.6 for s in CAND_SPECS[:4])
    assert CAND_SPECS[0][3] == 15 and CAND_SPECS[0][4] == 0
    # Dose tolerance widened 2026-12-25 after cycles 111 and 112:
    # every gentle slot carries it, slot 1 stays the paired EMA 0.90
    # arm, slot 2 runs the proven recipe on its own seed, slot 3 is
    # anchor 40 diversity. Hot slots keep strict minimum. Bars
    # unchanged.
    assert DOSE_TOLERANCE == 0.012
    assert CAND_SPECS[:4] == [
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.012, False),
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.90, 0.012, True),
        (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.012, False),
        (0.25, 0.10, 40.0, 14, 0, 16, 20.0, 0.98, 0.012, False),
    ]
    assert all(spec[8] == DOSE_TOLERANCE for spec in CAND_SPECS[:4])
    assert all(spec[8] == 0.0 for spec in CAND_SPECS[4:])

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
    assert DICTIONARY_WEIGHT == 6.0
    assert row_fresh_weight(row, 20.0) == 6.0
    assert row_fresh_weight({"source": "zeref-talk-teacher"}, 20.0) == 20.0
    assert row_fresh_weight({"source": "dolly-15k-cc-by-sa-3.0"}, 20.0) == 1.0
    receipt = dictionary_receipt([row, row, {"source": "chat"}])
    assert receipt == {"dictionary_rows": 2, "dictionary_weight": 6.0,
                       "dictionary_source": "zeref-dictionary-shelf",
                       "dictionary_rows_by_form": {"definition": 2},
                       "dictionary_rows_by_actual_weight": {"6.0": 2}}


def _replay_kept(evals, dose_tolerance, bar):
    # Mirror trainer consider(): raw first, then EMA, min anchor
    # updated before the replacement test at each eval.
    best = None
    min_score = None
    for step, raw, ema in evals:
        for score in (raw, ema):
            if min_score is None or score < min_score:
                min_score = score
            if snapshot_replaces_kept(
                    score, step, best[0] if best else None,
                    best[1] if best else 0, min_score, dose_tolerance,
                    bar):
                best = (score, step)
    return best


def test_dose_tolerance_replay_cycle112_keeps_deeper_snapshot():
    # Cycle 112 run 51722613702, candidate 0/2 trajectory, EMA 0.98.
    # Step 0 parent scored 3.355121, beating every kept snapshot;
    # tolerance 0.005 kept step 32 (applied 31, dose about 14.4).
    evals = [
        (16, 3.370472, 3.357516), (32, 3.363973, 3.359446),
        (48, 3.379944, 3.362718), (64, 3.371830, 3.365788),
        (80, 3.383475, 3.369390), (96, 3.367828, 3.370457),
        (112, 3.372129, 3.369703), (128, 3.368341, 3.370304),
        (144, 3.367610, 3.368709), (160, 3.376071, 3.370173),
        (176, 3.367096, 3.370310), (192, 3.371567, 3.369903),
        (208, 3.370272, 3.369951), (224, 3.368509, 3.369807),
        (240, 3.367886, 3.369078), (256, 3.372815, 3.369384),
        (272, 3.376637, 3.371155), (288, 3.373970, 3.372158),
        (304, 3.375589, 3.372868), (320, 3.374603, 3.373448),
    ]
    bar = 3.3718966868788
    assert _replay_kept(evals, 0.005, bar) == (3.359446, 32)
    score, step = _replay_kept(evals, DOSE_TOLERANCE, bar)
    assert (score, step) == (3.369384, 256)
    assert score <= bar
    # Applied about 253 after 3 spike skips: dose about 251, against
    # about 14.4 at the old kept snapshot.
    assert effective_dose(253, 0.98) > 250.0
    assert effective_dose(31, 0.98) < 15.0
    # Tolerance stays under the gate A allowance, 0.5 percent of the
    # re-scored pin A, so dose preference cannot spend past the bar.
    assert DOSE_TOLERANCE < 0.005 * 3.3551210814714434


def test_dose_tolerance_replay_cycle111_and_gate_clean_selection():
    # Cycle 111 candidate 0/2 trajectory: tolerance 0.005 kept step
    # 32, widened tolerance keeps step 96, still under the bar.
    evals = [
        (16, 3.364510, 3.351943), (32, 3.365589, 3.355121),
        (48, 3.372015, 3.358990), (64, 3.366009, 3.361594),
        (80, 3.366288, 3.362206), (96, 3.367557, 3.362836),
        (112, 3.370381, 3.364267), (128, 3.376373, 3.366599),
        (144, 3.368694, 3.368486), (160, 3.372558, 3.368133),
    ]
    bar = 3.3672424149066207
    assert _replay_kept(evals, 0.005, bar) == (3.355121, 32)
    assert _replay_kept(evals, DOSE_TOLERANCE, bar) == (3.362836, 96)
    # Cross-candidate: a deeper gate-clean challenger inside the
    # tolerance wins on dose; one past the bar never does.
    bars = {"chat_a": bar, "retention": 4.7526233196258545}
    shallow = {"index": 0, "chat_a_nll": 3.351943,
               "retention_nll": 4.3299, "effective_dose": 4.42}
    deep = {"index": 1, "chat_a_nll": 3.362836,
            "retention_nll": 4.3468, "effective_dose": 80.0}
    assert select_candidate([shallow, deep], bars)["index"] == 1
    past_bar = dict(deep, chat_a_nll=bar + 0.001)
    assert select_candidate([shallow, past_bar], bars)["index"] == 0


def test_workload_receipt_reports_candidate_recipe_not_globals():
    src = (Path(__file__).resolve().parents[1]
           / "scripts" / "zeref_continuation_006.py").read_text()
    # Cycle 112 receipts said chat 12 pretrain 2 (the globals) while
    # every candidate trained chat 15 pretrain 0 from its recipe.
    assert '"chat_per_batch":CHAT_PER_BATCH if chat_pool' not in src
    assert '"pretrain_per_batch":PRETRAIN_PER_BATCH if PRETRAIN_POOL' \
        not in src
    assert "chat_per_batch is None else chat_per_batch" in src
    assert "pretrain_per_batch is None else pretrain_per_batch" in src
