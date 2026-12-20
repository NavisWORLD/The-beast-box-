#!/usr/bin/env python3
"""Training recipe math for 006 candidates. Pure python, no torch.

Root cause measured 2026-12-19: gentle LR fixed retention (4.135 to 4.505,
bar 4.549) but chat still regressed (A 3.430 vs bar 3.368, B 3.527 vs bar
3.500). Batch was 4 game + 12 chat + 2 pretrain rows, decision loss extra on
game rows, chat sampled uniformly from about 10029 rows so about 42 fresh
rows were 0.42 percent of chat draws, about 16 fresh draws in a whole round.
The pull away from chat register dominated the fresh signal. Candidates now
vary mix and fresh weight and eval cadence, not only LR and anchor. Gate,
pin, selection rule and step lineage unchanged. Simulation below is an
estimate for ranking recipes, never a gate substitute.
"""
from __future__ import annotations
import math

# (lr_mult, lr_floor, anchor_mult, chat_per_batch, pretrain_per_batch,
#  eval_every, fresh_weight)
CAND_SPECS = [
    (0.25, 0.10, 4.0, 14, 0, 16, 12.0),
    (0.40, 0.10, 1.0, 12, 1, 16, 4.0),
    (0.30, 0.05, 4.0, 14, 0, 16, 12.0),
    (0.60, 0.10, 1.0, 12, 2, 32, 1.0),
    (0.25, 0.10, 4.0, 14, 0, 16, 8.0),
    (1.60, 0.30, 1.0, 12, 2, 32, 1.0),
]
FRESH_SOURCE_MARKERS = ("talk-lessons", "growing-self-study", "lessons-007")
GATE_BARS = {"chat_a": 3.368182819703221, "chat_b": 3.4995815868794913,
             "retention": 4.549}
PIN_CHAT_A = GATE_BARS["chat_a"] / 1.005

def is_fresh_source(source):
    return any(m in str(source or "") for m in FRESH_SOURCE_MARKERS)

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

def simulate(spec, base_lr=5e-5, fresh_rows=42, pool_rows=10029, steps=320):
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
