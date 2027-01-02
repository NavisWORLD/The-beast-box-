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

Absorption fix, 2026-12-22 (full finisher, training absorption lane):
the numbers above say strict minimum selection is the root, not only
the decay. EMA decay 0.98 has horizon 50 steps and half-life 34.3
steps, so the kept step 16 snapshot is 0.98**16 = 0.7238 parent and
only 0.2762 trained weights, an effective dose near 4.4 steps. All
four candidates kept step 16 with A spread only 3.352 to 3.354 across
lr_mult 0.08 to 0.25, because the kept weights were mostly parent in
every slot. Any later snapshot scored worse as the EMA caught up
(candidate 1: 3.352 at step 16 to 3.371 at step 304), so strict
minimum composite always keeps the earliest, most-parent snapshot,
and a dose-preferring snapshot inside one candidate could never beat
the strict-minimum candidate across candidates. The grid now runs a
paired absorption experiment on one identical raw trajectory:
candidate 0 is the proven recipe unchanged (EMA 0.98, strict
minimum, own seed is the paired seed). Candidate 1 is the same
recipe and same seed with EMA decay 0.90 (horizon 10 steps,
half-life 6.6 steps, parent weight at step 16 is 0.1853, trained
fraction 0.8147, effective dose near 13.0 steps at the same kept
step). Candidate 2 is the same recipe, seed and EMA 0.98 with a
bounded dose tolerance: a later snapshot replaces the kept snapshot
while its composite stays within 0.005 of the best composite seen
and at or under the unchanged chat A bar. Candidate 3 keeps grid
diversity (lr_mult 0.25, anchor 40). Selection across candidates
prefers higher effective dose only when both records are gate-clean
on the selection composite and retention bar and the challenger is
within 0.005 of the incumbent score; a challenger better by more
than 0.005 always wins, and when nothing is gate-clean strict
minimum wins exactly as before. Epsilon 0.005 is 0.15 percent of
chat A, under the documented seed noise near 0.03 and the gate A
tolerance 0.0168, and under the 0.016 headroom between the kept
3.352 and the 3.368 bar in run 51080307104. Bars never change, set B
never selects, step 0 stays diagnostic and never selectable.
Decision rule after the next round: if candidate 1 or 2 selects and
passes the unchanged gate, its rule becomes the default for every
slot and grid diversity returns; if both lose by more than 0.005,
trained weights cost real chat A at this mix and the next lever is
mix or dose, not snapshot choice; if step 0 beats every kept
snapshot, parent averaging was still hiding a mix cost and that is
reported plainly, never kept as learning.

Dose tolerance widened, 2026-12-25 (Lane C, cycles 109 to 112 receipts):
the decision rule above fired. Candidate 2 (dose tolerance 0.005)
selected and passed the unchanged gate in cycles 111 and 112, so the
rule becomes the default for every gentle slot. But 0.005 only buys
one eval step: kept applied steps were 31 of 317 in cycle 112 (run
51722613702) and 32 of 300 in cycle 111, effective dose about 14.4,
parent weight 0.53 at the kept EMA snapshot, and step 0 (parent
3.355121 in cycle 112) still beat every kept snapshot. The EMA score
then plateaus about 0.011 to 0.016 above its step 16 minimum while
staying under the chat A bar (cycle 112: minimum 3.357516 at step 16,
3.369384 at step 256, bar 3.371897), so a 0.005 tolerance snaps shut
at step 32 and discards 288 attempts. Fresh dose is diluted the same
way: the newest 700 lessons rows at weight 3.0 are about 11.7 percent
of chat draws, so 31 kept steps see about 54 fresh tranche draws and
the newest 96 aimed rows expect about 7 draws total. DOSE_TOLERANCE
is now 0.012, still under the gate A allowance (0.5 percent of pin A,
about 0.0168) and under the cycle 112 headroom from minimum to bar
(0.01438). Replaying the cycle 112 eval sequence, the kept snapshot
moves from step 32 to step 256 (applied about 253, effective dose
about 251) at score 3.369384, still under the unchanged bar; cycle
111 replay moves kept from step 32 to step 96. Snapshot replacement
still requires score at or under the actual chat A bar, selection
across candidates still requires both records gate-clean for dose
preference, set B still never selects, and every gate bar is
unchanged: a deeper snapshot that fails B or retention is held by
the gate exactly as before. The hot weak-anchor slots 4 and 5 keep
strict minimum. Candidate 3 diversity remains clock-skipped in the
parallel matrix (aggregate enforces the skip), so restoring it is a
separate workflow change, not bundled here. Slot 2, freed from the
paired tolerance arm, runs the proven recipe on its own seed.
"""
from __future__ import annotations
import math

# (lr_mult, lr_floor, anchor_mult, chat_per_batch, pretrain_per_batch,
#  eval_every, fresh_weight, ema_decay, dose_tolerance, paired_seed)
# Candidates 1 and 2 are paired with candidate 0: same recipe fields
# and same seed, so the raw training trajectory is identical and only
# the EMA decay (candidate 1) differs. Candidate 2 runs the proven
# recipe on its own seed, so the grid is no longer one raw trajectory
# read three ways. Every gentle slot carries the dose tolerance
# since the 2026-12-25 widening below.
DOSE_TOLERANCE = 0.012
CAND_SPECS = [
    (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.012, False),  # dose tolerance equals DOSE_TOLERANCE
    (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.90, 0.012, True),
    (0.15, 0.10, 20.0, 15, 0, 16, 20.0, 0.98, 0.012, False),
    (0.25, 0.10, 40.0, 14, 0, 16, 20.0, 0.98, 0.012, False),
    (0.40, 0.10, 1.0, 12, 1, 16, 4.0, 0.98, 0.0, False),
    (0.60, 0.10, 1.0, 12, 2, 32, 1.0, 0.98, 0.0, False),
]
# Corpus rows preserve the row source field, not the EXTRA file path.
# Talk rows say zeref-talk-teacher and self-study rows say
# zeref-self-study-taught, so path-shaped markers alone left fresh
# lessons at weight 1.0 in every recipe candidate.
FRESH_SOURCE_MARKERS = ("talk-lessons", "growing-self-study", "lessons-007",
                        "zeref-talk-teacher", "zeref-self-study-taught",
                        "zeref-live-dialogue", "zeref-owner-talk",
                        "zeref-autonomous-study", "zeref-teacher-correction-c136")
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
FRESH_TRANCHE_WEIGHT_CAP = 6.0
FRESH_TAIL_WEIGHT = 10.0

def is_fresh_row(row):
    if not isinstance(row, dict):
        return False
    return bool(row.get("fresh_tranche")) or is_fresh_source(row.get("source"))

# Dictionary exposure fix 2026-12-23: shelf rows entered the pool at
# weight 1, about 146 rows among 10374, so a round drew roughly 20
# dictionary rows total and most window words were never seen. Bounded
# weight 3.0, the same cap as the fresh tranche, with the wider slice
# in zeref_chat_corpus (frac 0.08, cap 242 at base 2788) gives about
# one expected draw per window row per candidate. The source string
# survives encode and pool_entry, so the weight reaches the trainer.
# Gate bars unchanged; the gate still decides every promotion.
DICTIONARY_SOURCE = "zeref-dictionary-shelf"
DICTIONARY_WEIGHT = 6.0


def is_dictionary_row(row):
    return isinstance(row, dict) and row.get("source") == DICTIONARY_SOURCE


# Talk copy shape exposure (2026-12-26, lane F): 216 rows built in the
# exact Talk assembly shape teach reading a secret word, senses label,
# or teacher fact out of labelled system context. At weight 1 in a
# pool near 10374 a round drew about 65 copy rows spread over 216, so
# most rows were never drawn. Bounded weight 3.0, the same cap as the
# fresh tranche and dictionary rows, gives about one expected draw
# per copy row per candidate. Candidate selection and gate bars are
# unchanged; this is training dose only.
TALK_COPY_SOURCE = "zeref-talk-copy-shape"
TALK_COPY_WEIGHT = 6.0
# Cycle125 mechanism fix: cycle124 gave every copy kind weight 6.0.
# Positive rows scored 0/72 while controls scored 12/24, so equal
# dose fed the refusal prior at the same rate as the copy operation.
# Positive secret, browser, and combined rows now carry the highest
# bounded copy weight, other positive kinds carry a middle weight,
# and controls carry a low weight. Total copy share stays bounded
# and is receipted by kind.
TALK_COPY_KIND_WEIGHTS = {
    "secret": 12.0,
    "secret_long": 12.0,
    "browser_folded_secret": 12.0,
    "combined": 12.0,
    "combined_long": 12.0,
    "senses": 8.0,
    "teacher": 8.0,
    "lesson": 8.0,
    "dictionary_unit": 12.0,
}
TALK_COPY_CONTROL_WEIGHT = 2.0


def is_talk_copy_row(row):
    return isinstance(row, dict) and row.get("source") == TALK_COPY_SOURCE


def talk_copy_weight(row):
    kind = str((row or {}).get("copy_kind") or "")
    if kind.startswith("control") or kind.endswith("_control"):
        return TALK_COPY_CONTROL_WEIGHT
    return TALK_COPY_KIND_WEIGHTS.get(kind, TALK_COPY_WEIGHT)


def talk_copy_receipt(rows):
    """Count Talk copy rows in a pool and the weights they get."""
    by_kind = {}
    count = 0
    for row in rows or []:
        if not is_talk_copy_row(row) and not (
                isinstance(row, dict) and row.get("copy_kind")):
            continue
        count += 1
        kind = str(row.get("copy_kind") or "unknown")
        bucket = by_kind.setdefault(kind, {
            "rows": 0, "weight": talk_copy_weight(row)})
        bucket["rows"] += 1
    return {"talk_copy_rows": count,
            "talk_copy_weight": TALK_COPY_WEIGHT if count else None,
            "talk_copy_weights_by_kind": by_kind,
            "talk_copy_source": TALK_COPY_SOURCE}


def dictionary_receipt(rows):
    """Count dictionary rows in a pool and the weight they get."""
    dictionary = [row for row in rows or [] if is_dictionary_row(row)]
    count = len(dictionary)
    by_form, by_weight = {}, {}
    for row in dictionary:
        weight = str(row_fresh_weight(row, DICTIONARY_WEIGHT))
        form = row.get("dictionary_form") or "definition"
        by_form[form] = by_form.get(form, 0) + 1
        by_weight[weight] = by_weight.get(weight, 0) + 1
    return {"dictionary_rows": count,
            "dictionary_weight": DICTIONARY_WEIGHT if count else None,
            "dictionary_source": DICTIONARY_SOURCE,
            "dictionary_rows_by_form": by_form,
            "dictionary_rows_by_actual_weight": by_weight}


def row_fresh_weight(row, fresh_weight):
    if isinstance(row, dict) and row.get("fresh_tail"):
        return FRESH_TAIL_WEIGHT
    if isinstance(row, dict) and row.get("fresh_tranche"):
        return min(float(fresh_weight), FRESH_TRANCHE_WEIGHT_CAP)
    if isinstance(row, dict) and row.get("copy_kind") and (
            is_talk_copy_row(row) or row.get("copy_kind") == "dictionary_unit"):
        return talk_copy_weight(row)
    if isinstance(row, dict) and row.get("source") in ("zeref-world-onboarding-001", "zeref-world-onboarding-002", "zeref-world-onboarding-003", "zeref-talk-repair-129", "zeref-sensory-education-001", "zeref-native-instruct-001", "zeref-contextual-category-001","zeref-instruct-loop-creative","zeref-public-training-001","zeref-vision-grounding-001","zeref-cloud-vision-grounding-002","zeref-teacher-instruction-binding-001"):
        return 3.0  # bounded foundation dose, reserved taught exposures still share existing budget
    if is_dictionary_row(row):
        return DICTIONARY_WEIGHT
    if is_talk_copy_row(row):
        return TALK_COPY_WEIGHT
    if is_fresh_row(row):
        return float(fresh_weight)
    return 1.0

FRESH_TRANCHE_ROWS = 700

def fresh_tranche_receipt(rows, fresh_weight=20.0):
    """Count lessons and fresh tranche rows and the weight they get."""
    lessons = 0
    fresh = 0
    weights = set()
    for row in rows or []:
        if not isinstance(row, dict):
            continue
        if "lessons-006" in str(row.get("source") or ""):
            lessons += 1
        if row.get("fresh_tranche"):
            fresh += 1
            weights.add(row_fresh_weight(row, fresh_weight))
    return {
        "lessons_006_rows": lessons,
        "fresh_tranche_rows": fresh,
        "fresh_tranche_weight": (min(weights) if weights else None),
        "fresh_tranche_weight_cap": FRESH_TRANCHE_WEIGHT_CAP,
        "recipe_fresh_weight": float(fresh_weight),
    }

def fresh_tranche_guard(rows, fresh_weight=20.0,
                        tranche_rows=FRESH_TRANCHE_ROWS, exact=False):
    """Fail closed when the tranche marker was dropped in transit.

    Run 106 trained with fresh_tranche_rows 0 while 700 newest
    lessons rows sat in the mix: encode and pool entry builders
    dropped the marker, so weight 3 never reached the trainer.
    A pool with at least a full tranche of lessons and zero fresh
    rows is that break, never a valid mix, so refuse to train.
    Pools with fewer lessons (fixtures, small mixes) pass.

    exact=True is for the corpus build, where the full tranche is
    marked before any encode step can drop a long row: a partial
    tranche there means the cap shuffle or an admission filter ate
    fresh rows, so the mix must not build at a silently smaller
    fresh dose. The trainer keeps the zero check only, because its
    pool is post-encode and a row over the token cap drops whole;
    its receipt still reports the exact count it trained on.
    """
    receipt = fresh_tranche_receipt(rows, fresh_weight)
    if receipt["lessons_006_rows"] >= tranche_rows \
            and receipt["fresh_tranche_rows"] == 0:
        raise ValueError(
            "fresh_tranche marker lost: %d lessons-006 rows in pool "
            "but 0 fresh_tranche rows; refusing to train at weight 1"
            % receipt["lessons_006_rows"])
    if exact and receipt["lessons_006_rows"] >= tranche_rows \
            and receipt["fresh_tranche_rows"] != tranche_rows:
        raise ValueError(
            "fresh_tranche incomplete: %d lessons-006 rows in pool "
            "but %d fresh_tranche rows, expected %d; refusing to "
            "build a mix at a silently smaller fresh dose"
            % (receipt["lessons_006_rows"],
               receipt["fresh_tranche_rows"], tranche_rows))
    return receipt

def pairing_receipt(seed, logs, paired_seed=False):
    """Optimizer and RNG pairing receipt for one candidate.

    Paired arms claim one identical raw trajectory from one seed.
    That claim is checkable only when attempted updates, applied
    optimizer steps, spike-skipped steps, optimizer group shape
    and every RNG stream seed ride in the candidate receipt.
    Applied must equal attempted minus skipped; anything else
    means the pairing story and the optimizer disagree.
    """
    attempted = applied = None
    skipped_steps = []
    group_lrs = group_params = None
    for entry in logs or []:
        if not isinstance(entry, dict):
            continue
        if "attempted_updates" in entry:
            attempted = entry["attempted_updates"]
            applied = entry.get("applied_optimizer_steps")
            group_lrs = entry.get("optimizer_group_lrs")
            group_params = entry.get("optimizer_group_params")
        if "skipped_batches" in entry:
            skipped_steps = [s.get("step") for s in
                             entry["skipped_batches"] or []
                             if isinstance(s, dict)]
    consistent = None
    if attempted is not None and applied is not None:
        consistent = bool(applied == attempted - len(skipped_steps))
    return {
        "seed": seed,
        "paired_seed": bool(paired_seed),
        "data_rng_seed": seed,
        "conditioning_rng_seed": seed ^ 0xC054,
        "mouth12_rng_seed": seed ^ 0x12D0,
        "attempted_updates": attempted,
        "applied_optimizer_steps": applied,
        "skipped_batch_steps": skipped_steps,
        "optimizer_group_lrs": group_lrs,
        "optimizer_group_params": group_params,
        "applied_equals_attempted_minus_skipped": consistent,
    }

def kept_dose_receipt(parent_steps, pin_steps, kept_step, attempted=320,
                      applied=None, kept_applied=None):
    """Kept dose beside the pin step counter, for the run report.

    The lineage counter advances by attempted updates per round. The
    kept snapshot may be far earlier (step 16 of 320 in run
    51080307104). Both numbers ride together so nobody reads the pin
    counter as learned dose.

    Attempted and applied are different counts: a spike-skipped
    batch is attempted but never reaches the optimizer, and a time
    budget break attempts fewer than the planned updates. Applied
    counts ride beside attempted so the receipt never claims
    optimizer steps that did not happen.
    """
    receipt = {
        "parent_training_steps": int(parent_steps),
        "pin_training_steps": int(pin_steps) if pin_steps is not None else None,
        "kept_step_this_round": int(kept_step),
        "attempted_this_round": int(attempted),
        "attempts_discarded_after_snapshot": int(attempted) - int(kept_step),
    }
    if applied is not None:
        receipt["applied_this_round"] = int(applied)
        receipt["skipped_this_round"] = int(attempted) - int(applied)
    if kept_applied is not None:
        receipt["kept_applied_step_this_round"] = int(kept_applied)
        receipt["skipped_before_kept_snapshot"] = (
            int(kept_step) - int(kept_applied))
    return receipt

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
    mult, floor, anchor, chat_pb, pre_pb, eval_every, fresh_w = spec[:7]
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
            "pretrain_per_batch", "eval_every", "fresh_weight",
            "ema_decay", "dose_tolerance", "paired_seed")
    values = tuple(spec) + (0.98, 0.0, False)
    return dict(zip(keys, values[:len(keys)]))


def ema_parent_weight(decay, step):
    """Parent fraction still inside an EMA snapshot at a kept step.

    The EMA starts at the parent weights, so after step updates the
    parent coefficient is decay**step. Decay 0 means raw weights, no
    parent averaging. Step 0 is the parent itself, weight 1.
    """
    if step <= 0:
        return 1.0
    if not decay:
        return 0.0
    return float(decay) ** int(step)


def effective_dose(step, decay, snapshot_kind="ema"):
    """Absorbed dose estimate: kept step times trained fraction.

    Step 16 at decay 0.98 gives 16 * 0.2762 = 4.4. Step 16 at decay
    0.90 gives 16 * 0.8147 = 13.0. Step 64 at decay 0.98 gives
    64 * 0.7255 = 46.4. A raw snapshot has no parent averaging, so
    its trained fraction is 1. This ranks snapshots for the bounded
    dose preference; it is never a gate input.
    """
    if step is None or int(step) <= 0:
        return 0.0
    if snapshot_kind == "raw":
        return float(step)
    return float(step) * (1.0 - ema_parent_weight(decay, step))


def snapshot_replaces_kept(score, step, best_score, best_step,
                           min_score, dose_tolerance,
                           chat_a_bar=None):
    """In-cycle snapshot choice for one candidate.

    Strict minimum always replaces. With a dose tolerance, a later
    snapshot also replaces the kept snapshot while its composite is
    within the tolerance of the best composite seen so far (the
    anchor is the true minimum, so replacements cannot chain upward)
    and at or under the chat A bar. The caller passes the actual
    bar measured this run (pin re-scored, with tolerance); the
    GATE_BARS constant is only the fallback for unmeasured calls
    and goes stale as the pin improves. Step 0 never reaches
    here; it is diagnostic only.
    """
    bar = GATE_BARS["chat_a"] if chat_a_bar is None else float(chat_a_bar)
    if best_score is None:
        return True
    if score < best_score and score <= min_score:
        return True
    if not dose_tolerance:
        return score < best_score
    return (step > best_step
            and score <= min_score + float(dose_tolerance)
            and score <= bar)


def _record_score(rec):
    score = rec.get("selection_score")
    if score is None:
        score = selection_score(rec["chat_a_nll"], rec["retention_nll"])
    return float(score)


def _record_dose(rec):
    dose = rec.get("effective_dose")
    if dose is not None:
        return float(dose)
    best = rec.get("best_in_cycle") or {}
    # Applied steps are the dose; the attempt number includes
    # spike-skipped batches that never updated the weights.
    step = best.get("best_in_cycle_applied_steps",
                    best.get("best_in_cycle_step"))
    if step is None:
        step = rec.get("kept_step", 0)
    recipe = rec.get("recipe") or {}
    decay = rec.get("ema_decay", recipe.get("ema_decay", 0.98))
    kind = best.get("best_in_cycle_snapshot_kind", "ema")
    return effective_dose(step, decay, kind)


def _bars(bars):
    """Actual selection bars, falling back to the stale constants.

    bars is {"chat_a": ..., "retention": ...} measured this run
    from the re-scored pin. GATE_BARS froze at an older pin, so
    dose preference judged gate-clean against headroom that may
    no longer exist. Gate bars themselves never change here;
    selection just stops reading the stale copy.
    """
    bars = bars or {}
    chat_a = bars.get("chat_a")
    retention = bars.get("retention")
    return {
        "chat_a": GATE_BARS["chat_a"] if chat_a is None else float(chat_a),
        "retention": (GATE_BARS["retention"] if retention is None
                      else float(retention)),
    }


def _gate_clean(rec, score, bars=None):
    bars = _bars(bars)
    retention = rec.get("retention_nll")
    return (score <= bars["chat_a"]
            and retention is not None
            and float(retention) <= bars["retention"])


def challenger_replaces(incumbent, challenger, bars=None):
    """Pairwise candidate selection, folded in index order.

    A challenger better by more than DOSE_TOLERANCE always wins.
    Within the tolerance, the higher effective dose wins only when
    both records are gate-clean on the selection composite and the
    retention bar, so dose preference can never spend gate headroom
    that is not there. Otherwise strict minimum wins, ties keep the
    earlier index. Set B is never an input.
    """
    inc_score = _record_score(incumbent)
    chal_score = _record_score(challenger)
    if chal_score < inc_score - DOSE_TOLERANCE:
        return True
    if (chal_score <= inc_score + DOSE_TOLERANCE
            and _gate_clean(incumbent, inc_score, bars)
            and _gate_clean(challenger, chal_score, bars)
            and _record_dose(challenger) > _record_dose(incumbent)):
        return True
    return chal_score < inc_score and not (
        _gate_clean(incumbent, inc_score, bars)
        and _gate_clean(challenger, chal_score, bars)
        and _record_dose(incumbent) > _record_dose(challenger))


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

def select_candidate(records, bars=None):
    """Fold challenger_replaces in index order.

    This is the same pairwise rule the split round applies as each
    candidate finishes, so the persisted best and the final selection
    over receipts always agree. Strict minimum still wins whenever
    the dose preference conditions are not met.
    """
    ordered = sorted(records, key=lambda r: int(r.get("index", 0)))
    best = ordered[0]
    for rec in ordered[1:]:
        if challenger_replaces(best, rec, bars):
            best = rec
    return best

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
