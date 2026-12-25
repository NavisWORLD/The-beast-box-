"""Training absorption contract, 2026-12-22 full finisher lane.

Root numbers from run 51080307104: all four candidates kept step 16
of 320, EMA decay 0.98, so the kept snapshot was 0.7238 parent and
the effective dose was near 4.4 steps. Strict minimum selection
always keeps the earliest, most-parent snapshot. The paired arms and
the bounded dose preference are pinned here. Gate bars unchanged,
set B never selects, step 0 diagnostic only.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from zeref_training_recipe import (  # noqa: E402
    CAND_SPECS, DOSE_TOLERANCE, GATE_BARS, challenger_replaces,
    effective_dose, ema_parent_weight, kept_dose_receipt,
    pairing_receipt, recipe_receipt, select_candidate,
    selection_score, snapshot_replaces_kept)


def _rec(index, score, dose, retention=4.40):
    return {"index": index, "selection_score": score,
            "chat_a_nll": score, "retention_nll": retention,
            "effective_dose": dose}


def test_ema_parent_weight_root_numbers():
    # Decay 0.98: horizon 50 steps, half-life 34.3 steps.
    assert abs(ema_parent_weight(0.98, 16) - 0.7237977205924956) < 1e-15
    assert abs(ema_parent_weight(0.98, 64) - 0.2744539) < 1e-6
    assert abs(ema_parent_weight(0.98, 320) - 0.0015566) < 1e-6
    # Decay 0.90: horizon 10 steps, half-life 6.6 steps.
    assert abs(ema_parent_weight(0.90, 16) - 0.1853020188851841) < 1e-15
    assert ema_parent_weight(0.98, 0) == 1.0
    assert ema_parent_weight(0, 16) == 0.0
    # Effective dose at the kept step 16 of run 51080307104.
    assert abs(effective_dose(16, 0.98) - 4.419236470520071) < 1e-12
    assert abs(effective_dose(16, 0.90) - 13.035167697837053) < 1e-12
    assert abs(effective_dose(64, 0.98) - 46.43497313746249) < 1e-9
    assert effective_dose(64, 0.98, "raw") == 64.0
    assert effective_dose(0, 0.98) == 0.0


def test_paired_absorption_grid():
    proven, ema_arm, dose_arm, diversity = CAND_SPECS[:4]
    # Widened 2026-12-25: every gentle slot carries the dose
    # tolerance after candidate 2 selected and passed the gate in
    # cycles 111 and 112 at kept applied step about 31 of 320.
    assert proven[7:] == (0.98, DOSE_TOLERANCE, False)
    # EMA arm shares every recipe field and the seed with candidate
    # 0, so the raw trajectory is identical and only decay differs.
    # Slot 2 runs the proven recipe on its own seed.
    assert ema_arm[:7] == proven[:7] and dose_arm[:7] == proven[:7]
    assert ema_arm[7:] == (0.90, DOSE_TOLERANCE, True)
    assert dose_arm[7:] == (0.98, DOSE_TOLERANCE, False)
    assert diversity[2] == 40.0 and diversity[9] is False
    assert diversity[8] == DOSE_TOLERANCE
    assert recipe_receipt(ema_arm)["ema_decay"] == 0.90
    assert recipe_receipt(dose_arm)["dose_tolerance"] == 0.012
    # Bars never move.
    assert GATE_BARS == {"chat_a": 3.368182819703221,
                         "chat_b": 3.4995815868794913,
                         "retention": 4.549}
    assert DOSE_TOLERANCE == 0.012


def test_snapshot_dose_tolerance_anchored_at_true_minimum():
    # Strict candidate: only a better score replaces.
    assert snapshot_replaces_kept(3.351, 32, 3.352, 16, 3.352, 0.0)
    assert not snapshot_replaces_kept(3.353, 32, 3.352, 16, 3.352, 0.0)
    # Dose arm: later snapshot within 0.005 of the true minimum and
    # under the chat A bar replaces, even though it scores worse.
    assert snapshot_replaces_kept(3.356, 64, 3.352, 16, 3.352, 0.005)
    # No chaining: the anchor stays the true minimum 3.352, so a
    # later 3.358 cannot ride on the kept 3.356.
    assert not snapshot_replaces_kept(3.358, 80, 3.356, 64, 3.352, 0.005)
    # Never past the unchanged chat A bar, never same or earlier step.
    assert not snapshot_replaces_kept(3.369, 64, 3.366, 16, 3.366, 0.005)
    assert not snapshot_replaces_kept(3.356, 16, 3.352, 16, 3.352, 0.005)
    # A new true minimum always replaces.
    assert snapshot_replaces_kept(3.350, 64, 3.356, 32, 3.350, 0.005)


def test_selection_prefers_dose_only_when_gate_clean_within_epsilon():
    proven = _rec(0, 3.352, effective_dose(16, 0.98))
    ema_arm = _rec(1, 3.355, effective_dose(16, 0.90))
    dose_arm = _rec(2, 3.357, effective_dose(64, 0.98))
    # Higher dose within tolerance and gate-clean replaces.
    assert challenger_replaces(proven, ema_arm)
    assert challenger_replaces(ema_arm, dose_arm)
    assert select_candidate([proven, ema_arm, dose_arm])["index"] == 2
    # Better by more than epsilon always wins, dose or not.
    better = _rec(3, 3.344, effective_dose(16, 0.98))
    assert challenger_replaces(dose_arm, better)
    # Worse by more than epsilon never wins on dose.
    worse = _rec(3, 3.365, effective_dose(320, 0.98))
    assert not challenger_replaces(proven, worse)
    # No dose preference when either side is not gate-clean: score
    # past the chat A bar, or retention past the retention bar.
    held = _rec(0, 3.380, effective_dose(16, 0.98))
    assert not challenger_replaces(held, _rec(1, 3.383, 100.0))
    ret_held = _rec(1, 3.355, 100.0, retention=4.600)
    assert not challenger_replaces(proven, ret_held)
    # Strict minimum still decides outside the dose conditions, and
    # ties keep the earlier index.
    assert select_candidate([_rec(0, 3.380, 4.4),
                             _rec(1, 3.379, 4.4)])["index"] == 1
    assert select_candidate([_rec(0, 3.352, 4.4),
                             _rec(1, 3.352, 4.4)])["index"] == 0


def test_trainer_wiring_paired_seed_and_receipts():
    src = (ROOT / "scripts" / "zeref_continuation_006.py").read_text()
    # Per-candidate decay and tolerance reach train_variant, paired
    # arms share candidate 0 seed, both selection paths use the same
    # pairwise rule, and receipts carry step 0 and effective dose.
    assert "ema_decay=ema_d,dose_tolerance=dose_tol" in src
    assert src.count("cseed=order_seed if ci==0 or paired else") == 2
    assert "challenger_replaces(best,rec,selection_bars_actual)" in src
    assert "challenger_replaces(best_rec,rec,selection_bars_actual)" in src
    assert src.count("pairing_receipt(cseed,l_c,paired)") == 2
    assert "ZEREF_006_SELECTION_BARS=" in src
    assert "selection_bars_actual" in src
    assert '"step0_selection_score"' in src
    assert '"effective_dose"' in src
    assert '"best_in_cycle_snapshot_kind"' in src
    # Step 0 stays diagnostic and never selectable.
    assert '"selectable":False' in src
    # No em dashes in the absorption lane files.
    recipe = (ROOT / "scripts" / "zeref_training_recipe.py").read_text()
    assert "\u2014" not in src and "\u2014" not in recipe


def test_selection_uses_actual_bars_not_stale_constants():
    # Stale GATE_BARS froze at an older pin. With a tighter actual
    # bar measured this run, dose preference must not spend
    # headroom that no longer exists. Gate bars do not move.
    proven = _rec(0, 3.352, effective_dose(16, 0.98))
    ema_arm = _rec(1, 3.355, effective_dose(16, 0.90))
    assert challenger_replaces(proven, ema_arm)  # stale fallback
    tighter = {"chat_a": 3.354, "retention": 4.549}
    assert not challenger_replaces(proven, ema_arm, tighter)
    assert select_candidate([proven, ema_arm], tighter)["index"] == 0
    ret_tighter = {"chat_a": 3.368182819703221, "retention": 4.39}
    assert not challenger_replaces(proven, ema_arm, ret_tighter)
    # Snapshot dose tolerance also stops at the actual bar.
    assert snapshot_replaces_kept(3.356, 64, 3.352, 16, 3.352, 0.005)
    assert not snapshot_replaces_kept(
        3.356, 64, 3.352, 16, 3.352, 0.005, chat_a_bar=3.354)
    # Retention excess is charged over the actual bar.
    assert selection_score(3.35, 4.40) == 3.35
    assert abs(selection_score(3.35, 4.40, 4.39) - 3.36) < 1e-12
    assert GATE_BARS["chat_a"] == 3.368182819703221
    assert GATE_BARS["retention"] == 4.549


def test_pairing_receipt_applied_vs_attempted():
    logs = [
        {"step0_selection_score": 3.40},
        {"attempted_updates": 320, "applied_optimizer_steps": 318,
         "optimizer_group_lrs": [7.5e-06, 7.5e-05],
         "optimizer_group_params": [120, 40]},
        {"skipped_batches": [{"step": 7}, {"step": 99}]},
    ]
    receipt = pairing_receipt(12345, logs, paired_seed=True)
    assert receipt["seed"] == 12345 and receipt["paired_seed"]
    assert receipt["data_rng_seed"] == 12345
    assert receipt["conditioning_rng_seed"] == 12345 ^ 0xC054
    assert receipt["mouth12_rng_seed"] == 12345 ^ 0x12D0
    assert receipt["attempted_updates"] == 320
    assert receipt["applied_optimizer_steps"] == 318
    assert receipt["skipped_batch_steps"] == [7, 99]
    assert receipt["optimizer_group_lrs"] == [7.5e-06, 7.5e-05]
    assert receipt["optimizer_group_params"] == [120, 40]
    assert receipt["applied_equals_attempted_minus_skipped"] is True
    # Applied claiming every attempt despite skips is inconsistent.
    logs[1]["applied_optimizer_steps"] = 320
    bad = pairing_receipt(12345, logs, paired_seed=True)
    assert bad["applied_equals_attempted_minus_skipped"] is False


def test_kept_dose_counts_applied_not_attempted():
    # Two spike skips before the kept snapshot and a time budget
    # break at attempt 200: attempted, applied and kept applied
    # are three different counts and the receipt says all three.
    receipt = kept_dose_receipt(51824, 52144, 16, attempted=200,
                                applied=197, kept_applied=14)
    assert receipt["attempted_this_round"] == 200
    assert receipt["applied_this_round"] == 197
    assert receipt["skipped_this_round"] == 3
    assert receipt["kept_step_this_round"] == 16
    assert receipt["kept_applied_step_this_round"] == 14
    assert receipt["skipped_before_kept_snapshot"] == 2
    assert receipt["attempts_discarded_after_snapshot"] == 184
    # EMA parent weight at the kept snapshot uses applied steps:
    # 0.98**14, not 0.98**16, because skipped batches never
    # updated the EMA.
    assert abs(ema_parent_weight(0.98, 14) - 0.98 ** 14) < 1e-15
    assert effective_dose(14, 0.98) < effective_dose(16, 0.98)


def test_trainer_applied_step_wiring():
    src = (ROOT / "scripts/zeref_continuation_006.py").read_text()
    # Snapshot choice and dose math run on applied steps.
    assert "snapshot_replaces_kept(score,applied," in src
    assert '"best_in_cycle_applied_steps":best[4]' in src
    assert "effective_dose(best[4],decay,best[3])" in src
    assert "ema_parent_weight(decay,applied)" in src
    # The report claims measured applied steps, never the plan.
    assert '"real_cpu_optimizer_steps_this_run":_applied_actual' in src
    assert '"cycle_optimizer_updates":_applied_actual' in src
    assert '"attempted_this_round":_attempted_actual' in src
    assert "kept_dose_receipt(parent" in src
    assert "applied=_applied_actual,kept_applied=_kept_applied" in src
