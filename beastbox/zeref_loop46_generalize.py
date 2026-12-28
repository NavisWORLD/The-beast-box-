"""Generalizable binding corrective inside loop46. Protocol and math only.

This module adds no parameters, no layer and no routing default. It defines
the preregistered corrective for the cycle-125 acquisition result: original
form 14/16, alternate 1/16, paraphrase 0/16, delayed 0/16 after 640
unrelated updates. The fix is train-only multi-form augmentation on
identities disjoint from every scored identity, answer and prompt, a
form-invariant contrastive margin across forms, and a consolidation and
replay curriculum against interference. Independent recollection is tested
only under an authorized exposure protocol: scored identities are exposed
through one declarative statement form, and the alternate and paraphrase
query templates are never trained on any identity.

Labels: cond62 real-absent and synthetic arms are kept separate and never
pooled. No MEASURED input is claimed. Behavioral targets are measurements
that trigger corrective education on a miss, never growth blockers.
"""

import math
import random

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import LN9, check, finite, margin_stats, paired_p

# Train templates are used only with train-split identities. The statement
# template is the single authorized exposure form: it is trained on train
# identities so the exposure mechanism itself is learned, then used for the
# taught member only of scored pairs. Scored prompt strings stay disjoint
# because scored identities are disjoint.
TRAIN_FORMS = {
    "lesson": "Return the {field} for {identity}.",
    "direct": "What is the {field} assigned to {identity}? Reply with the exact value.",
    "registry": "In the registry, which {field} belongs to {identity}?",
    "lookup": "Look up {identity} and state its {field}.",
    "statement": "Remember this registry fact: {identity} has {field}",
}
EXPOSURE_FORM = "statement"
# Scored query forms. "original" reuses the lesson template with unseen
# identities. "alternate" and "paraphrase" templates are untrained: they
# appear in no training step for any identity.
SCORED_FORMS = {
    "original": TRAIN_FORMS["lesson"],
    "alternate": "For {identity}, give only its registered {field}.",
    "paraphrase": (
        "If someone asks about {identity}, what {field} should they be "
        "told? Answer with the value alone."
    ),
}
UNTRAINED_QUERY_FORMS = ("alternate", "paraphrase")

TARGETS = dict(
    original_exact=0.80,
    alternate_exact=0.70,
    paraphrase_exact=0.70,
    delayed_fraction_of_immediate=0.80,
    mean_margin=LN9,
    margin_ci_lower=0.0,
    taught_control_p=0.01,
    adaptive_mean_passes=2.0,
    adaptive_pass_tolerance=0.10,
)

CURRICULUM = (
    dict(phase="acquire", kind="multi_form", replay_ratio=0.0),
    dict(phase="consolidate", kind="interference_plus_replay", replay_ratio=0.25),
    dict(phase="exposure", kind="statement_only", replay_ratio=0.0),
    dict(phase="challenge", kind="interference", replay_ratio=0.25),
)


def render(template, identity, field):
    return template.format(identity=identity, field=field)


def pair_margin(own_a, own_b, swap_ab, swap_ba):
    """Interaction margin. A common answer-format preference cancels."""
    return (finite(swap_ab) + finite(swap_ba) - finite(own_a) - finite(own_b)) / 2


def form_margins(rows):
    """rows: sequence of (own_a, own_b, swap_ab, swap_ba) summed NLLs, one
    tuple per prompt form of the same pair. Returns one margin per form."""
    check(len(rows) >= 2, "form invariance needs at least two forms")
    return torch.stack([pair_margin(*row) for row in rows])


def form_invariant_penalty(margins, temperature=0.5, worst_weight=1.0):
    """Mean per-form binding penalty plus a worst-form penalty.

    The mean term rewards binding in every form. The worst-form term makes
    the gradient concentrate on the form that transfers least, which is
    the measured failure: original-form acquisition with no alternate or
    paraphrase transfer. Both terms vanish only when every form margin
    clears ln 9, so a single strong form cannot satisfy the objective.
    """
    check(margins.ndim == 1 and len(margins) >= 2, "margins per form")
    check(
        math.isfinite(temperature)
        and temperature > 0
        and math.isfinite(worst_weight)
        and worst_weight >= 0,
        "penalty coefficients",
    )
    finite(margins)
    per_form = temperature * F.softplus((LN9 - margins) / temperature)
    worst = temperature * F.softplus((LN9 - margins.min()) / temperature)
    return per_form.mean() + worst_weight * worst


def invariance_gap(margins):
    """Spread between strongest and weakest form margin, in nats."""
    check(margins.ndim == 1 and len(margins) >= 2, "margins per form")
    return float((margins.max() - margins.min()).detach())


def curriculum_schedule(seed, acquire_steps, consolidate_steps, challenge_steps):
    """Deterministic update schedule. Consolidation and the replay
    challenge arm interleave one replay update per three interference
    updates. The no-replay challenge arm replaces replay slots with
    interference so total update count is matched."""
    for value in (acquire_steps, consolidate_steps, challenge_steps):
        check(type(value) is int and value >= 0, "schedule steps")
    rng = random.Random("generalize46:" + str(seed))
    schedule = [dict(phase="acquire", kind="multi_form") for _ in range(acquire_steps)]
    for phase, total in (
        ("consolidate", consolidate_steps),
        ("challenge", challenge_steps),
    ):
        kinds = [
            "replay" if (i + 1) % 4 == 0 else "interference" for i in range(total)
        ]
        rng.shuffle(kinds)
        schedule += [dict(phase=phase, kind=kind) for kind in kinds]
    return schedule


def replay_counts(schedule):
    counts = {}
    for entry in schedule:
        key = entry["phase"] + ":" + entry["kind"]
        counts[key] = counts.get(key, 0) + 1
    return counts


def audit_disjoint(plan):
    """Every split must be disjoint in identities, answers and all prompt
    strings, including scored query prompts. Returns the audit receipt."""
    seen = {}
    receipt = {}
    for split, pairs in plan.items():
        identities, answers, prompts = set(), set(), set()
        for pair in pairs:
            for member in pair["members"]:
                identities.add(member["identity"])
                answers.add(member["answer"])
                for form, prompt in member["prompts"].items():
                    check(form in TRAIN_FORMS or form in SCORED_FORMS, "unknown form")
                    prompts.add(prompt)
                    check(
                        member["answer"] not in prompt,
                        "answer leaks into prompt: copy, not binding",
                    )
        receipt[split] = dict(
            pairs=len(pairs),
            identities=len(identities),
            answers=len(answers),
            prompts=len(prompts),
        )
        for name, values in (
            ("identity", identities),
            ("answer", answers),
            ("prompt", prompts),
        ):
            overlap = values & seen.get(name, set())
            check(not overlap, f"split overlap {name}: {len(overlap)}")
            seen.setdefault(name, set()).update(values)
    return receipt


def guard_exposure(plan, training_prompts):
    """Authorized exposure guard. Training may contain train-split prompts
    and the taught member statement prompt of dev and test pairs. It may
    never contain a scored query prompt, a control identity, a control
    answer, or a control prompt in any form."""
    allowed = set()
    for pair in plan["train"]:
        for member in pair["members"]:
            allowed.update(member["prompts"][form] for form in TRAIN_FORMS)
    forbidden = set()
    for split in ("dev", "test"):
        for pair in plan[split]:
            taught = pair["members"][pair["taught"]]
            control = pair["members"][1 - pair["taught"]]
            allowed.add(taught["prompts"][EXPOSURE_FORM])
            for form, prompt in taught["prompts"].items():
                if form != EXPOSURE_FORM:
                    forbidden.add(prompt)
            forbidden.update(control["prompts"].values())
            forbidden.add(control["identity"])
            forbidden.add(control["answer"])
    bad = [p for p in training_prompts if p in forbidden or p not in allowed]
    check(not bad, f"unauthorized training prompt: {len(bad)}")
    return dict(training_prompts=len(training_prompts), allowed=len(allowed), clean=True)


def cond62_arms():
    """Real and synthetic cond62 are separate arms, never pooled. The real
    arm is absent-mask because no fresh MEASURED sensor input exists in
    this protocol; absent is labelled absent, not measured."""
    return [
        dict(name="real_absent", source="absent", label="ABSENT", pooled=False),
        dict(name="synthetic_correct", source="synthetic_slot12", label="SIMULATED", pooled=False),
        dict(name="synthetic_shuffled", source="synthetic_slot12", label="SIMULATED", pooled=False),
        dict(name="synthetic_zero", source="synthetic_slot12", label="SIMULATED", pooled=False),
    ]


def evaluate_generalization(immediate, delayed, margins_by_form, pairs_by_form):
    """Preregistered targets as measurements, per scored form.

    immediate and delayed map form to (hits, n) free-generation exact
    counts for taught members. margins_by_form maps form to teacher-forced
    interaction margins. pairs_by_form maps form to (taught, control)
    exact flags. A miss triggers corrective education, never a blocker.
    """
    forms = {}
    met = {}
    for form in SCORED_FORMS:
        hits, n = immediate[form]
        late_hits, late_n = delayed[form]
        check(n > 0 and 0 <= hits <= n and late_n == n and 0 <= late_hits <= n, "counts")
        stats = margin_stats(margins_by_form[form])
        p, wins, losses = paired_p(
            [(bool(a), bool(b)) for a, b in pairs_by_form[form]]
        )
        rate, late_rate = hits / n, late_hits / n
        forms[form] = dict(
            exact=hits,
            n=n,
            rate=rate,
            delayed_exact=late_hits,
            delayed_rate=late_rate,
            margin=stats,
            p_one_sided=p,
            discordant_wins=wins,
            discordant_losses=losses,
        )
        met[form + "_exact"] = rate >= TARGETS[form + "_exact"]
        met[form + "_delayed"] = (
            rate > 0 and late_rate >= TARGETS["delayed_fraction_of_immediate"] * rate
        )
        met[form + "_margin"] = (
            stats["mean"] >= TARGETS["mean_margin"]
            and stats["ci95_lower"] > TARGETS["margin_ci_lower"]
        )
        met[form + "_paired_p"] = p < TARGETS["taught_control_p"]
    return dict(
        forms=forms,
        targets=TARGETS,
        targets_met=met,
        all_targets_met=all(met.values()),
        corrective_education=not all(met.values()),
        growth_blocker=False,
        live_routing_earned=False,
    )


def compute_matched_verdict(adaptive, fixed2):
    """Adaptive earns a compute claim only at matched executed passes with
    lower NLL than independently fitted fixed2 on the same protocol. Same
    weights fixed2 is a diagnostic, reported separately by the caller."""
    for arm in (adaptive, fixed2):
        check(
            math.isfinite(arm["nll"]) and math.isfinite(arm["mean_passes"]), "arm metrics"
        )
    check(abs(fixed2["mean_passes"] - 2.0) < 1e-9, "fixed2 must execute 2 passes")
    matched = (
        abs(adaptive["mean_passes"] - TARGETS["adaptive_mean_passes"])
        <= TARGETS["adaptive_pass_tolerance"]
    )
    return dict(
        adaptive_nll=adaptive["nll"],
        fixed2_nll=fixed2["nll"],
        adaptive_mean_passes=adaptive["mean_passes"],
        fixed2_mean_passes=fixed2["mean_passes"],
        adaptive_macs_per_token=adaptive["macs_per_token"],
        fixed2_macs_per_token=fixed2["macs_per_token"],
        compute_matched=matched,
        adaptive_better=bool(matched and adaptive["nll"] < fixed2["nll"]),
        live_routing_earned=False,
    )
