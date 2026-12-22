#!/usr/bin/env python3
"""Training recipe math for 006 candidates. Pure python, no torch.

Root cause measured 2026-12-19 and 2026-12-20: gentle LR fixed retention
once (4.135 to 4.505, bar 4.549) but chat still regressed. Then recipe runs
50575663625 and 50584987802 both selected candidate 1 (lr_mult 0.4, anchor 1,
chat 12, pretrain 1, fresh weight 4) because selection was lowest set-A NLL
only. It won A (3.452 and 3.447, bar 3.368) while paying on fresh set B
(3.516 and 3.556, bar 3.500) and retention (4.685 and 4.677, bar 4.549).
The anchored chat-heavy candidates were never gated, so their B and
retention stayed unknown. Selection now scores A plus retention excess over
the unchanged retention bar, measured in-cycle on the restored snapshot.
Set B stays fresh and gate-only, never a selection input. The first four
candidates are all anchored and chat-heavy, because the hot weak-anchor
candidate won A and failed the gate twice. Simulation below is an estimate
for ranking recipes, never a gate substitute.

Composite proof run 50645949095 (2026-12-20, head 180ec0664abb): candidate
0 (0.25, anchor 4, chat 14, fresh 12) selected at composite 3.4739525861,
A 3.4739525861 vs bar 3.3681828197, B 3.5919881129 vs bar 3.4995815869,
retention 4.5283327103 vs bar 4.549, held. Candidates 1 to 3 scored
composite 3.5746259860, 3.6643455658, 3.7101059703: gentler, more anchored
(at mult 4 to 6), more chat and higher fresh weight did not help, because
anchor drift was only 0.0133 sum-squared at the winning step 64, so the
anchor loss was about 0.027 against a train loss near 3. Anchor mult 20
makes that term about 0.13, a real constraint. Fresh rows in that round
were 12 of 10326 (share 0.0137693632 at weight 12); the marker fix and the
landed talk lessons raise fresh rows to about 28, and weight 20 gives share
0.0515748757. Next grid keeps the winner as candidate 0, then varies anchor
strength and dose around it. Bars unchanged, set B never selects.

Proof run 50690530263 (2026-12-21, head b0c0013c1124): candidate 0
(0.25, anchor 4, chat 14, fresh 20) A 3.4385146636 retention
4.4930219650 best step 80; candidate 1 (0.25, anchor 20, chat 14,
fresh 20) A 3.4388170356 retention 4.3913154602 best step 112;
candidate 2 (0.15, anchor 20, chat 15, fresh 20) selected A
3.4305158836 retention 4.4853711128 best step 144, B 3.5587110662
vs bar 3.4995815869, held. Anchor 4 to 20 at fixed dose bought
retention minus 0.1017 for A plus 0.0003, so anchor 40 is worth one
slot. Lowest dose won A and peaked latest, so dose goes lower
(0.10 and 0.08). Fresh rows were 60 of 10374 at weight 20, share
0.1042 of chat draws, about 500 fresh draws per candidate or 8.3
repeats per fresh row, so one slot cuts fresh weight to 8. A and B
both sit about 0.08 worse than the pin, so this is parent drift
plus dose, not a set B only failure. Winner recipe stays candidate
0 so a growth round compares growth against the proven recipe.
Bars unchanged, set B never selects.

Kept dose diagnosis, run 51080307104 (2026-12-22): all four candidates
kept step 16 of 320, A 3.352 to 3.354 across lr_mult 0.08 to 0.25,
anchor 20 to 40, fresh weight 8 to 20. The kept snapshot is the EMA
weights (decay 0.98), so at step 16 about 72 percent of the EMA is
still the parent. EMA selection score then worsens steadily as the EMA
catches up to the trained weights (candidate 1: 3.352 at step 16 to
3.371 at step 304), while raw weights score worse than EMA at every
eval. Anchor drift stayed near 0.0007, so anchor pull is not the root.
Game rows are 1 of 16 per batch in the gentle candidates, so game pull
is small. The pattern is parent averaging plus a real A cost from the
current mix at any tested dose, not eval noise alone: the worsening is
monotone in EMA across all four candidates. No recipe change is proven
safe from this one round, so the grid is unchanged. Exact next
experiment: step 0 eval now logs the parent selection score before any
update (diagnostic only, never selectable, so a round cannot keep the
parent and call it learning). If step 0 beats step 16 again, the next
bounded change to test is one candidate slot with EMA decay 0.90
against the proven winner, same bars, set B still never selects.
"""
from __future__ import annotations
import math

# (lr_mult, lr_floor, anchor_mult, chat_per_batch, pretrain_per_batch,
#  eval_every, fresh_weight)
CAND_SPECS = [
    (0.15, 0.10, 20.0, 15, 0, 16, 20.0),
    (0.10, 0.10, 40.0, 15, 0, 16, 8.0),
    (0.25, 0.10, 40.0, 14, 0, 16, 20.0),
    (0.08, 0.10, 20.0, 15, 0, 16, 12.0),
    (0.40, 0.10, 1.0, 12, 1, 16, 4.0),
    (0.60, 0.10, 1.0, 12, 2, 32, 1.0),
]
# Corpus rows preserve the row source field, not the EXTRA file path.
# Talk rows say zeref-talk-teacher and self-study rows say
# zeref-self-study-taught, so path-shaped markers alone left fresh
# lessons at weight 1.0 in every recipe candidate.
FRESH_SOURCE_MARKERS = ("talk-lessons", "growing-self-study", "lessons-007",
                        "zeref-talk-teacher", "zeref-self-study-taught")
GATE_BARS = {"chat_a": 3.368182819703221, "chat_b": 3.4995815868794913,
             "retention": 4.549}
PIN_CHAT_A = GATE_BARS["chat_a"] / 1.005

def is_fresh_source(source):
    return any(m in str(source or "") for m in FRESH_SOURCE_MARKERS)

# Force feed roots 2026-12-22: fresh weight missed lessons-006 entirely.
# The corpus builder now marks only the newest 700 lessons rows with
# fresh_tranche. Their weight is bounded at 3.0 so 700 rows cannot take
# over the pool the way weight 20 on all 4401 lessons would. Talk and
# self-study TAUGHT rows keep the full recipe fresh weight.
FRESH_TRANCHE_WEIGHT_CAP = 3.0

def is_fresh_row(row):
    if not isinstance(row, dict):
        return False
    return bool(row.get("fresh_tranche")) or is_fresh_source(row.get("source"))

def row_fresh_weight(row, fresh_weight):
    if isinstance(row, dict) and row.get("fresh_tranche"):
        return min(float(fresh_weight), FRESH_TRANCHE_WEIGHT_CAP)
    if is_fresh_row(row):
        return float(fresh_weight)
    return 1.0

def kept_dose_receipt(parent_steps, pin_steps, kept_step, attempted=320):
    """Kept dose beside the pin step counter, for the run report.

    The lineage counter advances by attempted updates per round. The
    kept snapshot may be far earlier (step 16 of 320 in run
    51080307104). Both numbers ride together so nobody reads the pin
    counter as learned dose.
    """
    return {
        "parent_training_steps": int(parent_steps),
        "pin_training_steps": int(pin_steps) if pin_steps is not None else None,
        "kept_step_this_round": int(kept_step),
        "attempted_this_round": int(attempted),
        "attempts_discarded_after_snapshot": int(attempted) - int(kept_step),
    }

def fresh_share(fresh_rows, pool_rows, fresh_weight):
    if pool_rows <= 0 or fresh_rows <= 0:
        return 0.0
    w = fresh_rows * fresh_weight
    return w / (pool_rows - fresh_rows + w)

def lr_dose(lr, step, horizon=320, floor=0.1):
    """Integral of cosine LR schedule to step, in lr-times-steps units."""
    step = max(0, min(step, horizon))
    return lr * (floor * step + (1 - floor) * 0.5 *
                 (step + horizon / math.pi * math.sin(math.pi * step / horizon)))

def mix_pull(chat_per_batch, pretrain_per_batch, batch=16):
    """Share of row loss pulling away from chat register, decision extra incl."""
    game = max(0, batch - chat_per_batch)
    total = game + chat_per_batch + pretrain_per_batch
    return (game * 1.5 + pretrain_per_batch) / max(1, total)

def simulate(spec, base_lr=5e-5, fresh_rows=28, pool_rows=10326, steps=320):
    """Rank estimate fitted to the three gentle-grid observations.

    deltaA model: pull drift grows with dose squared over anchor, fresh and
    chat share give a bounded gain. Coefficients chosen so the old recipe
    (0.4, 0.1, 1, 12, 2, 32, 1) lands near observed A 3.430. Estimate only.
    """
    mult, floor, anchor, chat_pb, pre_pb, eval_every, fresh_w = spec
    # Best in cycle landed at steps 128 to 192, so dose to 192 ranks recipes.
    # Parent A is already behind the pin bar; delta vs pin is mostly that gap,
    # so the model starts at an estimated parent A of 3.435 and asks whether
    # fresh signal can close the gap before pull drift widens it.
    dose = lr_dose(base_lr * mult, 192, steps, floor)
    pull = mix_pull(chat_pb, pre_pb)
    share = fresh_share(fresh_rows, pool_rows, fresh_w)
    drift = 10500.0 * dose * dose * pull / anchor
    gain = 14.0 * share * dose + 3.0 * dose * max(0.0, chat_pb - 12) / 16.0
    chat_a = 3.435 + drift - gain
    chat_b = chat_a + 0.097
    retention = 4.1353306770 + 42000.0 * dose * dose * pull / anchor
    return {"chat_a_est": chat_a, "chat_b_est": chat_b,
            "retention_est": retention, "dose": dose, "mix_pull": pull,
            "fresh_share": share,
            "fresh_draws_est": steps * chat_pb * share,
            "passes_est": chat_a <= GATE_BARS["chat_a"] and
            chat_b <= GATE_BARS["chat_b"] and
            retention <= GATE_BARS["retention"]}

def recipe_receipt(spec):
    keys = ("lr_mult", "lr_floor", "anchor_mult", "chat_per_batch",
            "pretrain_per_batch", "eval_every", "fresh_weight")
    return dict(zip(keys, spec))


def selection_score(chat_a_nll, retention_nll,
                    retention_bar=None):
    """Composite selection: set A plus retention excess over the bar.

    Lower is better. A candidate that wins A by drifting language
    retention past the unchanged gate bar pays the full excess, so the
    two rejected 2026-12-20 selections score 3.452 + 0.136 = 3.588 and
    3.447 + 0.128 = 3.575 instead of winning on A alone. Set B is never
    an input here; it stays the fresh gate check.
    """
    bar = GATE_BARS["retention"] if retention_bar is None else retention_bar
    return float(chat_a_nll) + max(0.0, float(retention_nll) - float(bar))

def select_candidate(records):
    """Lowest composite selection score wins; ties keep the earlier index."""
    def key(rec):
        score = rec.get("selection_score")
        if score is None:
            score = selection_score(rec["chat_a_nll"], rec["retention_nll"])
        return (float(score), int(rec.get("index", 0)))
    return min(records, key=key)

def hebbian_lr(candidate_lr, base_lr, hebbian_lr=0.0003):
    """Scale the Hebbian dose with the candidate dose, never above base.

    The Hebbian group used a fixed 3e-4 for every candidate, so a gentle
    0.25x candidate still took the full Hebbian dose while its base and
    gear groups scaled down. Dose now connects across parameter groups:
    0.25x candidate, 0.25x Hebbian LR. Hotter candidates cap at the
    original Hebbian LR, never above it.
    """
    if not base_lr:
        return float(hebbian_lr)
    ratio = min(1.0, float(candidate_lr) / float(base_lr))
    return float(hebbian_lr) * ratio

def expanded_lr(candidate_lr):
    """Expanded tensors train at candidate LR: dose parity, ratio 1.0."""
    return float(candidate_lr)

def growth_dose_receipt(candidate_lr, base_lr, hebbian_lr_value=0.0003,
                        anchor_mult=1.0, expanded_tensors=0,
                        expanded_scalars=0):
    """Dose parity for expanded width and vocab tensors.

    Expanded tensors carry the approved parent slice inside the same
    tensor, so they train in the anchored base group at candidate LR.
    Before the fix they joined the unanchored Hebbian-dose group: at
    candidate 0.25x of a 5e-5 base that was 7.5e-5 against a 1.25e-5
    base dose, a 6x hot, unanchored dose on approved weights. After
    the fix the ratio is exactly 1 and the anchor covers them.
    """
    dose = hebbian_lr(candidate_lr, base_lr, hebbian_lr_value)
    return {
        "group": "base_anchored",
        "anchored": True,
        "candidate_lr": float(candidate_lr),
        "expanded_lr": float(candidate_lr),
        "hebbian_lr": dose,
        "dose_ratio_before": dose / float(candidate_lr) if candidate_lr else None,
        "dose_ratio_after": 1.0,
        "expanded_to_candidate_ratio": 1.0,
        "old_hebbian_group_lr": dose,
        "old_ratio_to_candidate": dose / float(candidate_lr) if candidate_lr else None,
        "anchor_mult": float(anchor_mult),
        "expanded_anchored": True,
        "anchor_reference": "grown_approved_parent_pre_wip",
        "expanded_tensors": int(expanded_tensors),
        "expanded_scalars": int(expanded_scalars),
        "gate_bars": dict(GATE_BARS),
        "set_b_selects": False,
    }
