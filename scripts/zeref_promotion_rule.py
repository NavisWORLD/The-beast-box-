#!/usr/bin/env python3
"""Zeref public-promotion predicate (the "training gate" Cory loosened on 2026-11-12).

Owner decision, recorded verbatim (Thu 2026-11-12, 2:37 PM CT, Cory / NavisWORLD):
  "lol losten the gate up haha ... he's going be who he's gonna be lol"
  then, asked which gate: "Loosen both the training gate and the chat door"

What changed (and what did not):
- STRICT_2026_10_22 (old, kept intact below for a one-line revert):
    promote = chat_not_worse_vs_14000 AND set-A ref_nll <= pin_bar * (1 + 0.005)
  where chat_not_worse_vs_14000 = ref_nll not worse AND ok_replies not fewer AND
  game-action leaks not more, all versus the public 14000 baseline.
- LOOSE_2026_11_12 (historical November policy):
    promote = set-A ref_nll <= pin_bar + 0.02 nats AND candidate game-action leaks == 0
  chat_not_worse is still computed and printed on every candidate; it no longer blocks.
- The leak screen stays HARD: it is an integrity check (game-key words leaking into chat
  replies), not a quality bar.
- Why 0.02 nats: the training gate already documents seed-to-seed noise on set A of about
  0.03 nats; the pin bar sits near 3.6 nats, so the old 0.5% relative tolerance was ~0.018
  nats. 0.02 nats keeps a promoted candidate inside the measured noise band of the pin
  (statistically indistinguishable, never clearly worse) while no longer letting a
  14000-baseline ok-reply count veto a candidate.
- Unchanged: eval sets, the pin re-score in every run (the bar), the training guard in
  scripts/zeref_continuation_006.py, the pin file (moves only through promotion), G1-G10,
  the fair gate, and the requirement that a candidate is a gate-approved release.

2026-12-27 Cory authorized a new measurement-only behavior policy. Historical
thresholds and decisions remain available for replay. New candidates require
complete finite measurements, verified technical round approval and provenance;
NLL/action-protocol reply leaks are corrective education, not quality vetoes.
No heldout data or admission screen is changed.
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from beastbox.zeref_measurement_policy import (
    MEASURE_2026_12_27, approval_matches_report, finite_nonnegative,
    technical_passed, sha256_string,
)

STRICT_2026_10_22 = "strict-2026-10-22"
LOOSE_2026_11_12 = "loose-2026-11-12"
PROMOTION_RULE = MEASURE_2026_12_27  # Historical rules remain explicit replay choices.

STRICT_RELATIVE_TOLERANCE = 0.005
LOOSE_NLL_TOLERANCE_NATS = 0.02

OWNER_DECISION = {
    "by": "Cory (NavisWORLD)",
    "at": "2026-11-12T14:37:00-06:00",
    "words": "Loosen both the training gate and the chat door",
    "context": "lol losten the gate up haha ... he's going be who he's gonna be lol",
}

CURRENT_OWNER_DECISION = {
    "by": "Cory (NavisWORLD)",
    "at": "2026-12-27T04:35:09-06:00",
    "words": "Behavioral failures trigger corrective education, never block growth/live Hebbian/promotion/export/deploy/live upgrade/wake authorization.",
    "technical_integrity_mandatory": True,
}

RULE_TEXT = {
    STRICT_2026_10_22: "within 0.5% of pin on set A AND chat_not_worse vs 14000 AND fresh held-out set B not worse (training gate)",
    LOOSE_2026_11_12: "set A ref_nll not worse than the re-scored pin by more than 0.02 nats AND candidate game-action leaks == 0 (hard); chat_not_worse vs 14000 report-only; fresh held-out set B still in the training gate",
    MEASURE_2026_12_27: "mandatory technical integrity and complete finite receipts; behavior, NLL and action-protocol reply leaks measured for corrective education",
}


def pin_bar(pin: dict, report: dict, ev: dict) -> float:
    """The bar is the pin re-scored in THIS run by the training gate (unchanged since Gate v2)."""
    g = (report or {}).get("recipe") or {}
    return g.get("chat_before_nll") or ((pin or {}).get("promotion") or {}).get("candidate_ref_nll") or ev["baseline"]["ref_nll"]


def evaluation_complete(ev):
    """Verify observed metrics agree with the verbatim reply receipts."""
    if (not isinstance(ev,dict) or ev.get("schema") != "rawrphos-chat-eval-v2"
            or type(ev.get("prompts_ref")) is not int or ev["prompts_ref"] <= 0
            or type(ev.get("prompts_chat")) is not int or ev["prompts_chat"] <= 0
            or not isinstance(ev.get("decoding"),dict)
            or ev["decoding"].get("same_for_baseline_and_candidate") is not True):
        return False
    for name in ("baseline","candidate"):
        rec=ev.get(name)
        if not isinstance(rec,dict) or not finite_nonnegative(rec.get("ref_nll")):
            return False
        replies=rec.get("replies")
        if (not isinstance(replies,list) or len(replies)!=ev["prompts_chat"]
                or any(not isinstance(r,dict) or not isinstance(r.get("prompt"),str)
                       or not isinstance(r.get("reply"),str) or type(r.get("ok")) is not bool
                       or type(r.get("action_leak")) is not bool for r in replies)
                or type(rec.get("action_leaks")) is not int
                or rec["action_leaks"]!=sum(r["action_leak"] for r in replies)
                or type(rec.get("ok_replies")) is not int
                or rec["ok_replies"]!=sum(r["ok"] for r in replies)
                or not finite_nonnegative(rec.get("warmth_report_only"))):
            return False
    b,c=ev["baseline"],ev["candidate"]
    if [r["prompt"] for r in b["replies"]] != [r["prompt"] for r in c["replies"]]:
        return False
    expected={"ref_nll_not_worse":c["ref_nll"]<=b["ref_nll"],
              "ok_replies_not_fewer":c["ok_replies"]>=b["ok_replies"],
              "no_more_game_action_leaks":c["action_leaks"]<=b["action_leaks"]}
    return (ev.get("gate")==expected and type(ev.get("chat_not_worse")) is bool
            and ev["chat_not_worse"] is all(expected.values()))


def decide(ev: dict, bar: float, rule: str = None, *, report=None,
           approval=None, model_sha=None, step=None, report_only=False) -> dict:
    rule = PROMOTION_RULE if rule is None else rule
    c = ev["candidate"]["ref_nll"]
    leaks = ev["candidate"].get("action_leaks")
    chat_not_worse = bool(ev.get("chat_not_worse"))
    if not isinstance(c, (int, float)) or not math.isfinite(c) or not isinstance(bar, (int, float)) or not math.isfinite(bar):
        raise ValueError("ref_nll or bar is not a finite number")
    if rule == STRICT_2026_10_22:
        tol = STRICT_RELATIVE_TOLERANCE
        nll_ok = c <= bar * (1 + tol)
        leaks_ok = True  # inside chat_not_worse (not more than 14000)
        ok = bool(chat_not_worse and nll_ok)
        tolerance = {"relative": tol}
    elif rule == LOOSE_2026_11_12:
        nll_ok = c <= bar + LOOSE_NLL_TOLERANCE_NATS
        leaks_ok = type(leaks) is int and leaks == 0
        ok = bool(nll_ok and leaks_ok)
        tolerance = {"absolute_nats": LOOSE_NLL_TOLERANCE_NATS}
    elif rule == MEASURE_2026_12_27:
        # Preserve the previous tolerance and leak measurements for comparison,
        # but neither is a veto on a technically valid candidate.
        nll_ok = c <= bar + LOOSE_NLL_TOLERANCE_NATS
        leaks_ok = type(leaks) is int and leaks == 0
        tolerance = {"absolute_nats":LOOSE_NLL_TOLERANCE_NATS, "report_only":True}
        technical = (approval_matches_report(approval,report,model_sha,step)
                     and evaluation_complete(ev) and finite_nonnegative(bar))
        ok = bool(technical and not report_only)
    else:
        raise ValueError(f"unknown promotion rule {rule!r}")
    result = {
        "schema": "zeref-promotion-decision-v2",
        "promotion_rule": rule,
        "rule": RULE_TEXT[rule],
        "candidate_ref_nll": c,
        "pin_ref_nll_bar": bar,
        "delta_vs_pin_nats": c - bar,
        "tolerance": tolerance,
        "nll_within_tolerance": bool(nll_ok),
        "candidate_action_leaks": leaks,
        "leak_screen_hard_zero": bool(leaks_ok) if rule == LOOSE_2026_11_12 else None,
        "chat_not_worse_vs_14000": chat_not_worse,
        "chat_not_worse_blocking": rule == STRICT_2026_10_22,
        "chat_gate_detail_report_only": ev.get("gate"),
        "owner_decision": OWNER_DECISION if rule == LOOSE_2026_11_12 else None,
        "promote": ok,
    }
    if rule == MEASURE_2026_12_27:
        result.update(policy=rule, report_only=bool(report_only),
            technical_gate=(report or {}).get("technical_gate"),
            candidate_checkpoint_sha256=model_sha,
            parent_checkpoint_sha256=(report or {}).get("parent_checkpoint_sha256"),
            canonical_lineage_root_sha256=(report or {}).get("canonical_lineage_root_sha256"),
            technical_integrity=bool(technical), behavioral_qualification_blockers=False,
            owner_decision=CURRENT_OWNER_DECISION,
            corrective_education=[key for key,value in
                {"nll_within_tolerance":nll_ok,"no_game_action_leaks":leaks_ok,
                 "chat_not_worse_vs_14000":chat_not_worse}.items() if not value])
    return result


def decision_from_files(pin, report_path, eval_path, checkpoint_dir, approval_path, *, report_only=False):
    report_bytes=Path(report_path).read_bytes()
    eval_bytes=Path(eval_path).read_bytes()
    report=json.loads(report_bytes);ev=json.loads(eval_bytes)
    model_sha=None;step=None;approval=None;approval_sha=None
    if not report_only:
        approval_bytes=Path(approval_path).read_bytes()
        approval=json.loads(approval_bytes)
        approval_sha=hashlib.sha256(approval_bytes).hexdigest()
        meta=json.loads((Path(checkpoint_dir)/"metadata.json").read_text())
        with (Path(checkpoint_dir)/"model.safetensors").open("rb") as handle:
            digest=hashlib.sha256()
            for chunk in iter(lambda:handle.read(1024*1024),b""):
                digest.update(chunk)
            actual=digest.hexdigest()
        if meta.get("checkpoint_sha256")==actual:
            model_sha=actual;step=meta.get("training_steps")
        if (meta.get("parent_checkpoint_sha256")!=report.get("parent_checkpoint_sha256")
                or meta.get("dataset_sha256")!=report.get("dataset_sha256")
                or meta.get("canonical_lineage_root_sha256")!=report.get("canonical_lineage_root_sha256")
                or meta.get("qbeast_id")!=report.get("qbeast_id")
                or meta.get("approved_cycle_count")!=report.get("approved_cycle_number_if_accepted")):
            model_sha=None
    # The old fallback bar is inappropriate for new policy proofs: the
    # current round must have measured the pin itself.
    bar=(report.get("recipe") or {}).get("chat_before_nll")
    d=decide(ev,bar,MEASURE_2026_12_27,report=report,approval=approval,
             model_sha=model_sha,step=step,report_only=report_only)
    pin_sha=pin.get("checkpoint_sha256")
    pin_measurement_verified=(sha256_string(pin_sha)
        and (report.get("recipe") or {}).get("gate_bar_checkpoint_sha256")==pin_sha
        and (report.get("recipe") or {}).get("gate_bar")=="public_pin")
    if not pin_measurement_verified:
        d.update(technical_integrity=False,promote=False)
    d.update(pin_checkpoint_sha256=pin_sha,pin_measurement_verified=pin_measurement_verified,
             report_sha256=hashlib.sha256(report_bytes).hexdigest(),
             approval_sha256=approval_sha,chat_eval_sha256=hashlib.sha256(eval_bytes).hexdigest())
    return d


def main(argv: list[str]) -> int:
    """zeref_promotion_rule.py PIN_JSON REPORT_JSON CHAT_EVAL_JSON OUT_JSON [extra-json]"""
    pin_p, rep_p, ev_p, out_p = argv[:4]
    extra = json.loads(argv[4]) if len(argv) > 4 else {}
    pin = json.load(open(pin_p))
    rep = json.load(open(rep_p))
    ev = json.load(open(ev_p))
    if set(extra)-{"report_only","publication_performed","source"}:
        raise ValueError("cannot override promotion decision fields")
    base=Path(rep_p).parent
    d=decision_from_files(pin,rep_p,ev_p,base/"accepted-checkpoint",base/"approval.json",
                          report_only=extra.get("report_only") is True)
    d.update(extra)
    json.dump(d, open(out_p, "w"), indent=1,allow_nan=False)
    key = "ZEREF_RECOVERY_PROMOTION_DECISION=" if d.get("report_only") else "ZEREF_PROMOTION_DECISION="
    print(key + json.dumps(d), flush=True)
    return 0 if d.get("report_only") or d.get("technical_integrity") is True else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
