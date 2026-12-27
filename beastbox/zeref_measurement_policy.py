"""Versioned owner policy: behavior is measured and corrected, not a veto.

The December policy does not alter historical approvals. Missing technical
evidence, contamination, invalid provenance, nonfinite state or rollback
failure still prevents approval. These helpers make the new receipt checkable
by training, promotion, resume, installer and pin validation independently.
"""
from __future__ import annotations

import math
import re

MEASURE_2026_12_27 = "measure-2026-12-27"
TECHNICAL_KEYS = frozenset({
    "measurements_finite", "behavior_measurements_complete", "parent_hash_verified",
    "candidate_hash_verified", "dataset_provenance_verified", "heldout_split_verified",
    "finite_model_and_optimizer", "rollback_verified", "optimizer_steps_verified",
    "no_new_qpu", "chat_mix_heldout_verified",
})
BEHAVIOR_KEYS = frozenset({
    "all_14_actions_valid", "teacher_agreement_not_worse",
    "heldout_nll_not_worse_than_5_percent",
    "language_retention_nll_not_worse_than_10_percent",
    "chat_heldout_nll_not_worse_than_public_pin",
    "chat_fresh_heldout_b_not_worse_than_pin",
    "native_heldout_policy_not_single_action", "character_no_rude_or_unsafe_regression",
})
NLL_KEYS = frozenset({
    "heldout_before_nll", "heldout_after_nll", "retention_before_nll",
    "retention_after_nll", "chat_a_before_nll", "chat_a_after_nll",
    "chat_b_before_nll", "chat_b_after_nll", "chat_public14k_ref_nll",
})
CANONICAL_ROOT = "37ca3f8fc9cdc0e78175508fc816ed02d5a12da1f3b106505715b7366fde5a48"
MODEL_ID = "bb-deada969"


def sha256_string(value):
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def finite(value):
    try:
        return type(value) in (int,float) and math.isfinite(value)
    except (OverflowError,TypeError,ValueError):
        return False


def finite_nonnegative(value):
    return finite(value) and value >= 0


def behavior_complete(behavior):
    return (isinstance(behavior, dict) and set(behavior) == BEHAVIOR_KEYS
            and all(type(value) is bool for value in behavior.values()))


def measurements_complete(measurements):
    return (isinstance(measurements, dict)
            and all(finite_nonnegative(measurements.get(key)) for key in NLL_KEYS)
            and all(finite(measurements.get(key)) for key in ("warmth_delta", "parent_warmth", "candidate_warmth")))


def rollback_complete(required, receipts):
    if type(required) is not bool or not isinstance(receipts, list):
        return False
    if required and not receipts:
        return False
    for rec in receipts:
        if not isinstance(rec, dict):
            return False
        if (rec.get("schema") != "zeref-growth-rollback-receipt/v1"
                or not sha256_string(rec.get("parent_checkpoint_sha256"))
                or not sha256_string(rec.get("grown_checkpoint_sha256"))
                or rec.get("rolled_back_checkpoint_sha256") != rec.get("parent_checkpoint_sha256")
                or rec.get("hash_verified") is not True
                or rec.get("function_preserving") is not True
                or not finite_nonnegative(rec.get("max_abs_logit_diff"))
                or not finite_nonnegative(rec.get("logit_tolerance"))
                or rec["max_abs_logit_diff"] > rec["logit_tolerance"]):
            return False
        step = rec.get("train_step_rollback")
        if step is not None:
            if (not isinstance(step, dict)
                    or step.get("rollback_exact_hash") is not True
                    or not sha256_string(step.get("parent_state_sha256"))
                    or step.get("rollback_state_sha256") != step.get("parent_state_sha256")
                    or not finite(step.get("rollback_logit_max_diff"))
                    or step["rollback_logit_max_diff"] != 0.0):
                return False
    return True


def technical_passed(gate):
    # Do not accept vacuous all({}) or an omitted check.
    return (isinstance(gate, dict) and set(gate) == TECHNICAL_KEYS
            and all(value is True for value in gate.values()))


def chat_mix_screen_complete(screen, actual_sha):
    """Only the verified final input bytes, not a pre-appender counter."""
    return (isinstance(screen,dict)
            and screen.get("schema")=="zeref-educational-heldout-screen/v1"
            and sha256_string(actual_sha) and screen.get("mix_sha256")==actual_sha
            and sha256_string(screen.get("oracle_sha256"))
            and sha256_string(screen.get("oracle_source_sha256"))
            and sha256_string(screen.get("oracle_file_sha256"))
            and sha256_string(screen.get("gate_sha256"))
            and type(screen.get("gate_hash_count")) is int and screen["gate_hash_count"]>0
            and type(screen.get("oracle_hash_count")) is int and screen["oracle_hash_count"]>0
            and type(screen.get("input_rows")) is int and screen["input_rows"]>0
            and screen.get("kept_rows")==screen["input_rows"]
            and type(screen.get("excluded_rows")) is int and screen["excluded_rows"]==0
            and type(screen.get("heldout_collisions_after")) is int and screen["heldout_collisions_after"]==0
            and type(screen.get("gate_collisions_after")) is int and screen["gate_collisions_after"]==0
            and type(screen.get("invalid_rows")) is int and screen["invalid_rows"]==0)


def technical_round_gate(*, measurements, behavior, parent_hash, verified_parent_hash,
                         candidate_hash, verified_candidate_hash, dataset_hash,
                         verified_dataset_hash, prior_dataset_hash, native_heldout_disjoint,
                         finite_state, rollback_required, rollback_receipts,
                         selected_steps, applied_steps, attempted_steps, no_new_qpu,
                         chat_mix_screen, chat_mix_sha):
    return {
        "measurements_finite": measurements_complete(measurements),
        "behavior_measurements_complete": behavior_complete(behavior),
        "parent_hash_verified": sha256_string(parent_hash) and parent_hash == verified_parent_hash,
        "candidate_hash_verified": sha256_string(candidate_hash) and candidate_hash == verified_candidate_hash,
        "dataset_provenance_verified": (sha256_string(dataset_hash)
            and dataset_hash == verified_dataset_hash and dataset_hash != prior_dataset_hash),
        "heldout_split_verified": native_heldout_disjoint is True,
        "finite_model_and_optimizer": finite_state is True,
        "rollback_verified": rollback_complete(rollback_required, rollback_receipts),
        "optimizer_steps_verified": (all(type(x) is int for x in (selected_steps,applied_steps,attempted_steps))
            and 0 < selected_steps <= applied_steps <= attempted_steps),
        "no_new_qpu": no_new_qpu is True,
        "chat_mix_heldout_verified":chat_mix_screen_complete(chat_mix_screen,chat_mix_sha),
    }


def corrective_education(behavior):
    """Named deficits for the existing corrective education path; not synthetic lessons."""
    return [{"measurement":key, "action":"corrective_education", "blocker":False}
            for key,value in sorted(behavior.items()) if value is False]


def round_report_passed(report):
    """Validate the new report, not merely the historical gate result."""
    if not isinstance(report, dict) or report.get("round_policy") != MEASURE_2026_12_27:
        return False
    recipe=report.get("recipe") or {}
    m=report.get("technical_measurements") or {}
    mapping={"chat_a_before_nll":"chat_before_nll","chat_a_after_nll":"chat_after_nll",
             "chat_b_before_nll":"chat_b_before_nll","chat_b_after_nll":"chat_b_after_nll",
             "chat_public14k_ref_nll":"chat_gate_public14k_ref_nll"}
    return (
        report.get("accepted_as_next_training_parent") is True
        and report.get("schema") == "beastbox-zeref-resumable-training-cycle-006"
        and report.get("qbeast_id") == MODEL_ID
        and report.get("canonical_lineage_root_sha256") == CANONICAL_ROOT
        and report.get("production_promoted") is False
        and type(report.get("new_ibm_qpu_jobs")) is int and report["new_ibm_qpu_jobs"] == 0
        and all(sha256_string(report.get(key)) for key in
                ("parent_checkpoint_sha256", "candidate_checkpoint_sha256", "dataset_sha256"))
        and report["parent_checkpoint_sha256"] != report["candidate_checkpoint_sha256"]
        and type(report.get("parent_training_steps")) is int
        and type(report.get("candidate_training_steps")) is int
        and 0 < report["parent_training_steps"] < report["candidate_training_steps"]
        and type(report.get("approved_cycle_number_if_accepted")) is int
        and report["approved_cycle_number_if_accepted"] > 0
        and all(m.get(k)==recipe.get(v) for k,v in mapping.items())
        and all(m.get(k)==report.get(k) for k in
            ("heldout_before_nll","heldout_after_nll","retention_before_nll","retention_after_nll"))
        and technical_passed(report.get("technical_gate"))
        and chat_mix_screen_complete(report.get("chat_mix_heldout_screen"),recipe.get("chat_mix_sha256"))
        and measurements_complete(report.get("technical_measurements"))
        and behavior_complete(report.get("behavioral_gate"))
        and report.get("gate") == report["behavioral_gate"]
        and rollback_complete(report.get("rollback_required"), report.get("growth_rollback_receipts"))
        and report.get("corrective_education") == corrective_education(report["behavioral_gate"])
    )


def approval_matches_report(approval, report, model_sha, step):
    return (round_report_passed(report) and isinstance(approval, dict)
            and approval.get("schema") == "zeref-native-approved-cycle-v1"
            and approval.get("qbeast_id") == MODEL_ID
            and approval.get("approved") is True
            and approval.get("production_promoted") is False
            and approval.get("round_policy") == MEASURE_2026_12_27
            and approval.get("technical_gate") == report["technical_gate"]
            and approval.get("checkpoint_sha256") == model_sha == report["candidate_checkpoint_sha256"]
            and approval.get("parent_checkpoint_sha256") == report["parent_checkpoint_sha256"]
            and approval.get("dataset_sha256") == report["dataset_sha256"]
            and approval.get("canonical_lineage_root_sha256") == CANONICAL_ROOT
            and type(step) is int and step == report.get("candidate_training_steps")
            and approval.get("approved_cycle_count") == report.get("approved_cycle_number_if_accepted"))


def current_pin_policy_passed(promo):
    """Structural proof for a new-policy pin, independent of behavior values."""
    if not isinstance(promo, dict) or promo.get("promotion_rule") != MEASURE_2026_12_27:
        return False
    decision = promo.get("promotion_decision")
    rollback = promo.get("rollback")
    return (isinstance(decision, dict)
            and decision.get("policy") == MEASURE_2026_12_27
            and decision.get("promote") is True
            and decision.get("technical_integrity") is True
            and decision.get("pin_measurement_verified") is True
            and decision.get("report_only") is False
            and technical_passed(decision.get("technical_gate"))
            and decision.get("candidate_checkpoint_sha256") == promo.get("candidate_sha256")
            and decision.get("candidate_ref_nll") == promo.get("candidate_ref_nll")
            and decision.get("candidate_action_leaks") == promo.get("candidate_leaks")
            and decision.get("chat_not_worse_vs_14000") is promo.get("chat_not_worse")
            and type(promo.get("chat_not_worse")) is bool
            and type(promo.get("candidate_leaks")) is int and promo["candidate_leaks"] >= 0
            and all(finite_nonnegative(promo.get(key)) for key in ("baseline_ref_nll","candidate_ref_nll"))
            and decision.get("canonical_lineage_root_sha256") == CANONICAL_ROOT
            and all(sha256_string(decision.get(key)) for key in
                    ("candidate_checkpoint_sha256","parent_checkpoint_sha256","report_sha256","approval_sha256","chat_eval_sha256"))
            and promo.get("chat_eval_sha256") == decision.get("chat_eval_sha256")
            and sha256_string(promo.get("release_asset_sha256"))
            and isinstance(rollback, dict) and sha256_string(rollback.get("checkpoint_sha256"))
            and rollback.get("checkpoint_sha256")==decision.get("pin_checkpoint_sha256")
            and sha256_string(rollback.get("previous_pin_sha256"))
            and sha256_string(rollback.get("release_asset_sha256"))
            and isinstance(rollback.get("release_tag"),str)
            and rollback["release_tag"].endswith(rollback["checkpoint_sha256"][:12])
            and type(rollback.get("training_steps")) is int
            and rollback["checkpoint_sha256"] != promo.get("candidate_sha256"))
