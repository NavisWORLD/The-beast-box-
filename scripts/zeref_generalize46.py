"""Generalizable binding corrective inside loop46. Sidecar only, pin unchanged.

Corrective for the cycle-125 acquisition result (original 14/16, alternate
1/16, paraphrase 0/16, delayed 0/16 after 640 unrelated updates):

1. Train-only multi-form augmentation on train-split identities disjoint
   from every scored identity, answer and prompt, across five forms
   including the declarative statement form.
2. Form-invariant contrastive margin: each acquire step scores two forms
   of one pair and penalizes the mean and worst form interaction margin.
3. Consolidation and replay curriculum: interference interleaves with
   replay at a preregistered 1-in-4 ratio, and the 640-update delayed
   challenge compares replay against no-replay at matched update count.
4. Authorized exposure protocol: scored dev and test identities are
   exposed only through the statement form for the taught member. Control
   identities, answers and prompts never enter training. Alternate and
   paraphrase query templates are untrained on every identity.
5. Compute-matched fixed2 versus adaptive, independently fitted on the
   identical protocol, adaptive tau calibrated on dev only to mean
   executed passes 2.0. Cond62 real-absent and synthetic arms are
   reported separately and never pooled. No MEASURED input is claimed.

Hebbian accounting: canonical own rows commit exactly one logical write
per token. Swap, hard and scoring branches commit zero. No architecture
replacement, no pin change, no live routing.
"""

import argparse
import copy
import json
import math
import os
import random
import time
from dataclasses import replace
from pathlib import Path

import torch
from torch.nn import functional as F

from beastbox.zeref_loop46 import LN9, Loop46, Route, beta, check, macs, margin_stats
from beastbox.zeref_loop46_generalize import (
    CURRICULUM,
    EXPOSURE_FORM,
    SCORED_FORMS,
    TARGETS,
    TRAIN_FORMS,
    audit_disjoint,
    compute_matched_verdict,
    cond62_arms,
    curriculum_schedule,
    evaluate_generalization,
    form_invariant_penalty,
    form_margins,
    guard_exposure,
    invariance_gap,
    render,
    replay_counts,
)
from scripts.zeref_acquire46 import cache_example, tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import PIN, Chain, canonical, digest, engine, preflight, save_sidecar

FIELDS = ("code", "object", "place", "action", "tag")
FORM_ORDER = tuple(TRAIN_FORMS)


def design(seed, train_pairs, dev_pairs, test_pairs):
    """Disjoint identities, answers and prompt strings across splits."""
    rng = random.Random("generalize46-design:" + str(seed))
    total = train_pairs + dev_pairs + test_pairs
    numbers = iter(rng.sample(range(1000000, 9999999), total * 4))
    plan = {}
    for split, count in (("train", train_pairs), ("dev", dev_pairs), ("test", test_pairs)):
        pairs = []
        for i in range(count):
            field = FIELDS[i % len(FIELDS)]
            members = []
            for _ in range(2):
                identity = "Zavi" + str(next(numbers))
                answer = (
                    str(next(numbers))
                    if field in ("code", "tag")
                    else field + str(next(numbers))
                )
                prompts = {
                    form: render(template, identity, field)
                    for form, template in {**TRAIN_FORMS, **SCORED_FORMS}.items()
                }
                members.append(dict(identity=identity, answer=answer, prompts=prompts))
            pairs.append(dict(field=field, members=members, taught=rng.randrange(2)))
        plan[split] = pairs
    audit_disjoint(plan)
    return plan


def decode_budget(e, plan):
    """Lock one arm-independent cap that can fit every scored answer plus EOS.

    Counts measure tokenizer survival only; no answer or query enters optimization.
    """
    lengths = {m["identity"]: len(e.tokenizer.encode(" " + m["answer"], add_eos=True))
               for pair in plan["test"] for m in pair["members"]}
    check(lengths and min(lengths.values()) > 0, "nonempty answer tokens")
    cap = max(12, max(lengths.values()) + 1)
    check(cap <= e.max_new_tokens, "host cannot fit scored answers")
    return cap, lengths


def pair_rows(e, pair, form):
    a, b = pair["members"]
    pa, pb = a["prompts"][form], b["prompts"][form]
    return [
        cache_example(e, p, q)
        for p, q in ((pa, a["answer"]), (pb, b["answer"]), (pa, b["answer"]), (pb, a["answer"]))
    ]


def exposure_rows(e, pair, swap_answer):
    taught = pair["members"][pair["taught"]]
    prompt = taught["prompts"][EXPOSURE_FORM]
    return [cache_example(e, prompt, taught["answer"]), cache_example(e, prompt, swap_answer)]


class Trainer:
    """One independently fitted arm. Projected guard identical to the
    acquisition lane: interior target 0.95 under the unchanged 0.999999
    coupled spectral guard. No gate relaxation."""

    def __init__(self, e, seed, fixed, journal, arm):
        torch.manual_seed(seed)
        self.e, self.fixed, self.journal, self.arm = e, fixed, journal, arm
        self.loop = Loop46()
        self.opt = torch.optim.SGD(self.loop.parameters(), lr=0.002)
        self.opened = None
        self.dev_opened = None
        self.step = 0
        self.tau = 0.99
        self.training_prompts = []

    def _alpha(self):
        return 0.0 if self.opened is None else min(1.0, (self.step - self.opened) / 16)

    def _opening(self, ce):
        core = [p for n, p in self.loop.named_parameters()
                if n not in ("w_out", "halt_w", "halt_b")]
        grads = torch.autograd.grad(ce, core, retain_graph=True, allow_unused=True)
        norm = math.sqrt(sum(float(g.detach().double().square().sum())
                             for g in grads if g is not None))
        if self.opened is None and float(self.loop.w_out.detach().norm()) > 1e-8 and norm > 1e-10:
            self.opened = self.step
        return norm

    def _apply(self, total, ce, hard_ce, margins, alpha, ponder, committed, counterfactual, meta, canonical_positions):
        total.backward()
        torch.nn.utils.clip_grad_norm_(self.loop.parameters(), 1.0, error_if_nonfinite=True)
        before = {k: v.detach().clone() for k, v in self.loop.state_dict().items()}
        self.opt.step()
        accepted, projection, proposal = True, 1.0, None
        try:
            proposal = self.loop.bound()
            check(math.isfinite(proposal), "nonfinite recurrence proposal")
            if proposal > 0.95:
                projection = 0.95 / proposal
                with torch.no_grad():
                    identity = torch.eye(self.loop.d)
                    self.loop.w_hh.copy_(projection * (identity + self.loop.w_hh) - identity)
                    for name in ("w_hs", "w_sh", "w_ss"):
                        getattr(self.loop, name).mul_(projection)
            bound = self.loop.guard()
        except ValueError:
            self.loop.load_state_dict(before)
            self.opt.state.clear()
            accepted, projection, bound = False, 0.0, self.loop.guard()
        row = dict(
            stage="train", arm=self.arm, step=self.step,
            loss=float(total.detach()), ce=float(ce.detach()),
            hard_ce=float(hard_ce.detach()),
            margins=[float(x) for x in margins.detach()] if margins is not None else [],
            invariance_gap=invariance_gap(margins) if margins is not None and len(margins) >= 2 else None,
            alpha=alpha, beta=ponder, opened=self.opened, accepted=accepted,
            guard_projection_fraction=projection, guard_proposal_bound=proposal,
            spectral_bound=bound, committed_writes=committed,
            logical_canonical_positions=canonical_positions, persistent_writes=0,
            counterfactual_committed_writes=0, counterfactual_forwards=counterfactual,
            **meta,
        )
        check(committed == canonical_positions and committed > 0 and counterfactual >= 0, "write accounting")
        self.journal.append(row)
        self.step += 1
        return row

    def multi_form_step(self, pair, forms, cached, phase, kind="multi_form"):
        check(len(forms) >= 2, "multi-form step needs two forms")
        self.opt.zero_grad(set_to_none=True)
        ce_parts, hard_parts, expected_parts, margin_rows = [], [], [], []
        committed = counterfactual = canonical_positions = 0
        prompts = []
        for form in forms:
            rows = cached[form]
            soft = [tail(self.e, self.loop, r, soft=True, fixed=self.fixed, commit=i < 2)
                    for i, r in enumerate(rows)]
            hard = [tail(self.e, self.loop, r, soft=False, fixed=self.fixed) for r in rows[:2]]
            ce_parts.append(sum(x[0] for x in soft[:2]) / sum(x[1] for x in soft[:2]))
            hard_parts.append(sum(x[0] for x in hard) / sum(x[1] for x in hard))
            expected_parts.append(torch.cat([x[2].expect().flatten() for x in soft[:2]]).mean())
            margin_rows.append(tuple(x[0] for x in soft))
            committed += sum(x[4] for x in soft)
            canonical_positions += sum(r.tokens for r in rows[:2])
            counterfactual += len(soft[2:]) + len(hard)
            prompts += [m["prompts"][form] for m in pair["members"]]
        ce = torch.stack(ce_parts).mean()
        hard_ce = torch.stack(hard_parts).mean()
        self._opening(ce)
        margins = form_margins(margin_rows)
        alpha = self._alpha()
        ponder = beta(self.step, self.dev_opened, maximum=0.001, warm=16)
        total = ce + 0.5 * hard_ce + alpha * form_invariant_penalty(margins) \
            + ponder * torch.stack(expected_parts).mean()
        self.training_prompts += prompts
        return self._apply(total, ce, hard_ce, margins, alpha, ponder, committed,
                           counterfactual,
                           dict(phase=phase, kind=kind, forms=list(forms), prompts=prompts), canonical_positions)

    def exposure_step(self, pair, rows, swap_answer):
        """Authorized statement exposure for the taught member only. The
        swap answer comes from the train pool, so the control identity,
        answer and prompts never enter training."""
        taught = pair["members"][pair["taught"]]
        prompt = taught["prompts"][EXPOSURE_FORM]
        self.opt.zero_grad(set_to_none=True)
        own = tail(self.e, self.loop, rows[0], soft=True, fixed=self.fixed, commit=True)
        swap = tail(self.e, self.loop, rows[1], soft=True, fixed=self.fixed)
        hard = tail(self.e, self.loop, rows[0], soft=False, fixed=self.fixed)
        ce, hard_ce = own[0] / own[1], hard[0] / hard[1]
        self._opening(ce)
        margin = (swap[0] - own[0]).reshape(1)
        alpha = self._alpha()
        ponder = beta(self.step, self.dev_opened, maximum=0.001, warm=16)
        penalty = 0.5 * F.softplus((LN9 - margin) / 0.5).mean()
        total = ce + 0.5 * hard_ce + alpha * penalty + ponder * own[2].expect().mean()
        self.training_prompts.append(prompt)
        return self._apply(total, ce, hard_ce, margin, alpha, ponder, own[4], 2,
                           dict(phase="exposure", kind="statement_only",
                                forms=[EXPOSURE_FORM], prompts=[prompt],
                                taught_identity=taught["identity"],
                                swap_answer_source="train_pool"), rows[0].tokens)

    def interference_step(self, row, prompt, phase):
        self.opt.zero_grad(set_to_none=True)
        soft = tail(self.e, self.loop, row, soft=True, fixed=self.fixed, commit=True)
        hard = tail(self.e, self.loop, row, soft=False, fixed=self.fixed)
        ce, hard_ce = soft[0] / soft[1], hard[0] / hard[1]
        self._opening(ce)
        total = ce + 0.5 * hard_ce
        return self._apply(total, ce, hard_ce, None, 0.0, 0.0, soft[4], 1,
                           dict(phase=phase, kind="interference", forms=[],
                                prompts=[prompt]), row.tokens)


@torch.no_grad()
def eval_groups(e, loop, groups, tau, fixed):
    """Teacher-forced NLL, margin, executed depth. Scoring commits zero."""
    nll_sum, ntokens, margins, hist = 0.0, 0, [], [0] * 4
    for rows in groups:
        losses = []
        for i, r in enumerate(rows):
            loss, n, tape, _logits, committed = tail(e, loop, r, soft=False, fixed=fixed, tau=tau)
            check(committed == 0, "scoring committed a write")
            losses.append(float(loss))
            if i < 2:
                nll_sum += float(loss)
                ntokens += n
                bins = torch.bincount(tape.depth.flatten(), minlength=5)[1:].tolist()
                hist = [a + b for a, b in zip(hist, bins)]
        margins.append((losses[2] + losses[3] - losses[0] - losses[1]) / 2)
    mean_passes = sum((j + 1) * n for j, n in enumerate(hist)) / sum(hist)
    return dict(nll=nll_sum / ntokens, supervised_tokens=ntokens,
                margin=sum(margins) / len(margins), margins=margins, hist=hist,
                mean_passes=mean_passes, macs_per_token=macs(loop.d, mean_passes))


def score_forms(e, loop, pairs, cached, tau, fixed, journal, arm, stage, generation_cap, answer_tokens):
    """Free-generation exact plus teacher-forced margin per scored form.
    Verbatim replies journaled. Live Route with cache commits exactly one
    Hebbian write per token; scoring branches commit zero."""
    c = torch.zeros(1, 62)
    mask = c.bool()
    immediate, margins_by_form, pairs_by_form = {}, {}, {}
    for form in SCORED_FORMS:
        groups = [cached[(id(pair), form)] for pair in pairs]
        scored = eval_groups(e, loop, groups, tau, fixed)
        margins_by_form[form] = scored["margins"]
        hits, flags = 0, []
        for i, pair in enumerate(pairs):
            member_flags = []
            for j, member in enumerate(pair["members"]):
                local = copy.copy(e)
                route = Route(e.model, loop, c, mask, "live", fixed=fixed, tau=tau)
                local.model = route
                started = time.perf_counter_ns()
                reply = local.complete(
                    "user: " + member["prompts"][form] + "\nassistant:",
                    max_tokens=generation_cap, temperature=0, use_cache=True)
                hit = reply.strip() == member["answer"]
                member_flags.append(hit)
                journal.append(dict(
                    stage=stage, arm=arm, form=form, pair=i,
                    identity=member["identity"], taught=j == pair["taught"],
                    prompt=member["prompts"][form], reply=reply,
                    reply_sha256=digest(reply.encode()), match=hit,
                    committed_writes=route.committed_writes,
                    counterfactual_committed_writes=0,
                    executed_hist=route.executed_histogram,
                    executed_passes=route.total_passes,
                    loop_cache_bytes=route.peak_loop_cache_bytes,
                    answer_tokens=answer_tokens[member["identity"]], generation_cap=generation_cap,
                    latency_ns=time.perf_counter_ns() - started))
            hits += member_flags[pair["taught"]]
            flags.append((member_flags[pair["taught"]], member_flags[1 - pair["taught"]]))
        immediate[form] = (hits, len(pairs))
        pairs_by_form[form] = flags
        journal.append(dict(stage=stage + "_teacher_forced", arm=arm, form=form,
                            nll=scored["nll"], margin=scored["margin"],
                            margins=scored["margins"], hist=scored["hist"],
                            mean_passes=scored["mean_passes"],
                            macs_per_token=scored["macs_per_token"]))
    return immediate, margins_by_form, pairs_by_form


def run(e, directory, seed, train_pairs, dev_pairs, test_pairs, acquire_epochs,
        consolidate_steps, exposure_doses, challenge_steps):
    torch.set_num_threads(max(1, min(4, os.cpu_count() or 1)))
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=False)
    journal = Chain(path / "events.jsonl")
    plan = design(seed, train_pairs, dev_pairs, test_pairs)
    generation_cap, answer_tokens = decode_budget(e, plan)
    (path / "plan.json").write_bytes(canonical(plan))
    schedule = curriculum_schedule(seed, acquire_epochs * train_pairs,
                                   consolidate_steps, challenge_steps)
    journal.append(dict(
        stage="locked", pin=PIN, plan_sha=digest(canonical(plan)), seed=seed,
        generation_cap=generation_cap, answer_tokens=answer_tokens,
        sizes=dict(train=train_pairs, dev=dev_pairs, test=test_pairs),
        acquire_epochs=acquire_epochs, consolidate_steps=consolidate_steps,
        exposure_doses=exposure_doses, challenge_steps=challenge_steps,
        curriculum=list(CURRICULUM), schedule_counts=replay_counts(schedule),
        train_forms=list(TRAIN_FORMS), scored_forms=list(SCORED_FORMS),
        untrained_query_forms=["alternate", "paraphrase"],
        exposure_form=EXPOSURE_FORM, targets=TARGETS, cond62_arms=cond62_arms(),
        disjoint_audit=audit_disjoint(plan),
        no_scored_identity_answer_prompt_training=True,
        control_never_exposed=True, production_pin_changed=False,
        live_routing=False))
    train_cache = [{form: pair_rows(e, pair, form) for form in TRAIN_FORMS}
                   for pair in plan["train"]]
    scored_cache = {}
    for split in ("dev", "test"):
        for pair in plan[split]:
            for form in SCORED_FORMS:
                scored_cache[(id(pair), form)] = pair_rows(e, pair, form)
    train_answers = [m["answer"] for p in plan["train"] for m in p["members"]]
    exposure_cache = {}
    for split in ("dev", "test"):
        for i, pair in enumerate(plan[split]):
            swap = train_answers[(i * 7 + 3) % len(train_answers)]
            exposure_cache[(split, i)] = (exposure_rows(e, pair, swap), swap)
    interference = []
    for j in range(20):
        prompt = f"What is {j} plus 19?"
        interference.append((cache_example(e, prompt, str(j + 19)), prompt))
    c = torch.zeros(1, 62)
    preflight(e.model, Loop46(), c, c.bool())
    journal.append(dict(stage="preflight", exact=True, production_pin_changed=False))

    def fit_arm(arm, fixed):
        trainer = Trainer(e, seed, fixed, journal, arm)
        rng = random.Random("generalize46-arm:" + str(seed))
        for epoch in range(acquire_epochs):
            order = list(range(train_pairs))
            rng.shuffle(order)
            for i in order:
                forms = [FORM_ORDER[(epoch + i) % len(FORM_ORDER)],
                         FORM_ORDER[(epoch + i + 2) % len(FORM_ORDER)]]
                trainer.multi_form_step(plan["train"][i], forms, train_cache[i], "acquire")
        for j, entry in enumerate(s for s in schedule if s["phase"] == "consolidate"):
            if entry["kind"] == "replay":
                i = rng.randrange(train_pairs)
                forms = [FORM_ORDER[(j + i) % len(FORM_ORDER)],
                         FORM_ORDER[(j + i + 3) % len(FORM_ORDER)]]
                trainer.multi_form_step(plan["train"][i], forms, train_cache[i],
                                        "consolidate", kind="replay")
            else:
                row, prompt = interference[j % len(interference)]
                trainer.interference_step(row, prompt, "consolidate")
        for split in ("dev", "test"):
            for _dose in range(exposure_doses):
                order = list(range(len(plan[split])))
                rng.shuffle(order)
                for i in order:
                    rows, swap = exposure_cache[(split, i)]
                    trainer.exposure_step(plan[split][i], rows, swap)
            if split == "dev":
                dev_groups = [scored_cache[(id(p), "original")] for p in plan["dev"]]
                if fixed is None:
                    cdfs = []
                    with torch.no_grad():
                        for group in dev_groups:
                            for r in group[:2]:
                                tape = tail(e, trainer.loop, r, soft=True)[2]
                                cdfs.append(tape.p.cumsum(-1).reshape(-1, 4)[:, :3])
                    tau, predicted = choose_tau(torch.cat(cdfs), target=2.0)
                else:
                    tau, predicted = 0.99, 2.0
                trainer.tau = tau
                journal.append(dict(stage="dev_calibration", arm=arm, tau=tau,
                                    predicted_mean_passes=predicted,
                                    dev=eval_groups(e, trainer.loop, dev_groups, tau, fixed),
                                    test_selection=False))
        journal.append(dict(stage="exposure_guard", arm=arm,
                            **guard_exposure(plan, trainer.training_prompts)))
        return trainer

    results, trainers = {}, {}
    for arm, fixed in (("adaptive", None), ("fixed2", 2)):
        trainer = fit_arm(arm, fixed)
        trainers[arm] = trainer
        immediate, margins, flags = score_forms(
            e, trainer.loop, plan["test"], scored_cache, trainer.tau, fixed,
            journal, arm, "immediate", generation_cap, answer_tokens)
        results[arm] = dict(immediate=immediate, margins=margins, flags=flags)
        journal.append(dict(stage="immediate_summary", arm=arm, tau=trainer.tau,
                            exact={f: list(v) for f, v in immediate.items()}))
    dev_stats = margin_stats(eval_groups(
        e, trainers["adaptive"].loop,
        [scored_cache[(id(p), "original")] for p in plan["dev"]],
        trainers["adaptive"].tau, None)["margins"])
    journal.append(dict(stage="dev_acquisition", margin=dev_stats))

    challenge = [s for s in schedule if s["phase"] == "challenge"]
    delayed = {}
    weights_sha = None
    for branch, arm, use_replay in (("adaptive_replay", "adaptive", True),
                                    ("adaptive_noreplay", "adaptive", False),
                                    ("fixed2_replay", "fixed2", True)):
        trainer = trainers[arm]
        saved = {k: v.detach().clone() for k, v in trainer.loop.state_dict().items()}
        saved_opt = copy.deepcopy(trainer.opt.state_dict())
        saved_step, saved_prompts = trainer.step, list(trainer.training_prompts)
        if dev_stats["acquisition_measurable"] and trainer.dev_opened is None:
            trainer.dev_opened = trainer.step
        rng = random.Random("generalize46-challenge:" + str(seed))
        replay_toggle = 0
        for j, entry in enumerate(challenge):
            if use_replay and entry["kind"] == "replay":
                replay_toggle += 1
                if replay_toggle % 2 == 0:
                    i = rng.randrange(test_pairs)
                    rows, swap = exposure_cache[("test", i)]
                    trainer.exposure_step(plan["test"][i], rows, swap)
                else:
                    i = rng.randrange(train_pairs)
                    forms = [FORM_ORDER[(j + i) % len(FORM_ORDER)],
                             FORM_ORDER[(j + i + 2) % len(FORM_ORDER)]]
                    trainer.multi_form_step(plan["train"][i], forms, train_cache[i],
                                            "challenge", kind="replay")
            else:
                row, prompt = interference[j % len(interference)]
                trainer.interference_step(row, prompt, "challenge")
        guard_exposure(plan, trainer.training_prompts)
        late, late_margins, late_flags = score_forms(
            e, trainer.loop, plan["test"], scored_cache, trainer.tau,
            trainer.fixed, journal, branch, "delayed", generation_cap, answer_tokens)
        delayed[branch] = dict(exact=late, margins=late_margins, flags=late_flags)
        journal.append(dict(stage="delayed_summary", branch=branch,
                            exact={f: list(v) for f, v in late.items()}))
        if branch == "adaptive_replay":
            weights_sha = save_sidecar(trainer.loop, path / "adaptive_replay.pt",
                                       journal.head, trainer.step)
            journal.append(dict(stage="weights", branch=branch, sha=weights_sha))
        trainer.loop.load_state_dict(saved)
        trainer.opt.load_state_dict(saved_opt)
        trainer.step = saved_step
        trainer.training_prompts = saved_prompts
        trainer.dev_opened = None

    synth_groups = []
    for i, pair in enumerate(plan["test"]):
        group = []
        for r in scored_cache[(id(pair), "original")]:
            cc = torch.zeros(1, 62)
            cc[0, 12] = 1.0 if i % 2 == 0 else -1.0
            mm = torch.zeros_like(cc, dtype=torch.bool)
            mm[0, 12] = True
            group.append(replace(r, c=cc, mask=mm))
        synth_groups.append(group)
    n = len(synth_groups)
    synth_variants = {
        "synthetic_correct": synth_groups,
        "synthetic_shuffled": [
            [replace(r, c=synth_groups[(i + 1) % n][j].c,
                     mask=synth_groups[(i + 1) % n][j].mask)
             for j, r in enumerate(group)]
            for i, group in enumerate(synth_groups)],
        "synthetic_zero": [
            [replace(r, c=torch.zeros_like(r.c), mask=torch.zeros_like(r.mask))
             for r in group] for group in synth_groups],
    }
    cond62_report = {"real_absent": dict(
        label="ABSENT", note="primary arm, absent mask, no MEASURED input claimed")}
    for name, groups in synth_variants.items():
        cond62_report[name] = dict(label="SIMULATED", **eval_groups(
            e, trainers["adaptive"].loop, groups, trainers["adaptive"].tau, None))
    journal.append(dict(stage="cond62", arms=cond62_report, pooled=False))

    original_groups = [scored_cache[(id(p), "original")] for p in plan["test"]]
    adaptive_eval = eval_groups(e, trainers["adaptive"].loop, original_groups,
                                trainers["adaptive"].tau, None)
    fixed2_eval = eval_groups(e, trainers["fixed2"].loop, original_groups,
                              trainers["fixed2"].tau, 2)
    summary = dict(
        schema="zeref-loop46-generalize/v1", pin=PIN, seed=seed,
        production_pin_changed=False, live_routing_earned=False,
        independent_recollection_protocol=(
            "authorized statement exposure, untrained alternate and "
            "paraphrase query forms"),
        adaptive_tau=trainers["adaptive"].tau, generation_cap=generation_cap,
        immediate={f: list(v) for f, v in results["adaptive"]["immediate"].items()},
        fixed2_immediate={f: list(v) for f, v in results["fixed2"]["immediate"].items()},
        delayed_replay={f: list(v) for f, v in delayed["adaptive_replay"]["exact"].items()},
        delayed_noreplay={f: list(v) for f, v in delayed["adaptive_noreplay"]["exact"].items()},
        delayed_fixed2_replay={f: list(v) for f, v in delayed["fixed2_replay"]["exact"].items()},
        verdict=evaluate_generalization(
            results["adaptive"]["immediate"], delayed["adaptive_replay"]["exact"],
            results["adaptive"]["margins"], results["adaptive"]["flags"]),
        noreplay_verdict=evaluate_generalization(
            results["adaptive"]["immediate"], delayed["adaptive_noreplay"]["exact"],
            results["adaptive"]["margins"], results["adaptive"]["flags"]),
        compute_matched=compute_matched_verdict(adaptive_eval, fixed2_eval),
        same_weights_fixed2_diagnostic=eval_groups(
            e, trainers["adaptive"].loop, original_groups,
            trainers["adaptive"].tau, 2),
        cond62=cond62_report, dev_acquisition=dev_stats, weights_sha=weights_sha)
    head = journal.append(dict(stage="decision", **summary))
    summary.update(head=head, rows=journal.count)
    (path / "summary.json").write_bytes(canonical(summary))
    print(json.dumps(summary, indent=2), flush=True)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("checkpoint")
    ap.add_argument("output")
    ap.add_argument("--seed", type=int, default=4617)
    ap.add_argument("--train-pairs", type=int, default=16)
    ap.add_argument("--dev-pairs", type=int, default=8)
    ap.add_argument("--test-pairs", type=int, default=16)
    ap.add_argument("--acquire-epochs", type=int, default=24)
    ap.add_argument("--consolidate-steps", type=int, default=256)
    ap.add_argument("--exposure-doses", type=int, default=24)
    ap.add_argument("--challenge-steps", type=int, default=640)
    a = ap.parse_args()
    run(engine(a.checkpoint), a.output, a.seed, a.train_pairs, a.dev_pairs,
        a.test_pairs, a.acquire_epochs, a.consolidate_steps,
        a.exposure_doses, a.challenge_steps)
