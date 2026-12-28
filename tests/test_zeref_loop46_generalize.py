import math

import pytest
import torch

from beastbox.zeref_loop46 import LN9
from beastbox.zeref_loop46_generalize import (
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
    pair_margin,
    replay_counts,
)
from scripts.zeref_generalize46 import design


def test_pair_margin_cancels_format_preference():
    own_a = torch.tensor(2.0, requires_grad=True)
    own_b = torch.tensor(3.0, requires_grad=True)
    swap_ab = torch.tensor(2.0, requires_grad=True)
    swap_ba = torch.tensor(3.0, requires_grad=True)
    margin = pair_margin(own_a, own_b, swap_ab, swap_ba)
    assert margin.item() == 0
    form_invariant_penalty(torch.stack([margin, margin])).backward()
    assert own_a.grad > 0 and own_b.grad > 0
    assert swap_ab.grad < 0 and swap_ba.grad < 0


def test_form_invariant_penalty_punishes_weakest_form():
    strong = torch.tensor([LN9 + 2, LN9 + 2])
    one_weak = torch.tensor([LN9 + 6, 0.0])
    assert form_invariant_penalty(one_weak) > form_invariant_penalty(strong)
    even = torch.tensor([2.0, 2.0])
    spread = torch.tensor([4.0, 0.0])
    assert form_invariant_penalty(spread) > form_invariant_penalty(even)
    assert invariance_gap(spread) == 4.0
    margins = form_margins([
        (torch.tensor(1.0), torch.tensor(1.0), torch.tensor(4.0), torch.tensor(4.0)),
        (torch.tensor(2.0), torch.tensor(2.0), torch.tensor(3.0), torch.tensor(3.0)),
    ])
    assert margins.tolist() == [3.0, 1.0]
    with pytest.raises(ValueError):
        form_margins([(torch.tensor(1.0),) * 4])
    with pytest.raises(ValueError):
        form_invariant_penalty(torch.tensor([1.0, 2.0]), temperature=0)


def test_design_disjoint_and_untrained_query_templates():
    plan = design(4617, 16, 8, 16)
    assert plan == design(4617, 16, 8, 16)
    receipt = audit_disjoint(plan)
    assert receipt["test"]["pairs"] == 16
    train_templates = set(TRAIN_FORMS.values())
    assert SCORED_FORMS["alternate"] not in train_templates
    assert SCORED_FORMS["paraphrase"] not in train_templates
    assert SCORED_FORMS["original"] == TRAIN_FORMS["lesson"]
    plan["test"][0]["members"][0]["answer"] = plan["train"][0]["members"][0]["answer"]
    with pytest.raises(ValueError, match="split overlap"):
        audit_disjoint(plan)


def test_exposure_guard_allows_statement_only():
    plan = design(99, 4, 2, 2)
    allowed = []
    for pair in plan["train"]:
        for member in pair["members"]:
            allowed += [member["prompts"][f] for f in TRAIN_FORMS]
    for split in ("dev", "test"):
        for pair in plan[split]:
            allowed.append(pair["members"][pair["taught"]]["prompts"]["statement"])
    assert guard_exposure(plan, allowed)["clean"]
    pair = plan["test"][0]
    taught = pair["members"][pair["taught"]]
    control = pair["members"][1 - pair["taught"]]
    for bad in (
        taught["prompts"]["alternate"],
        taught["prompts"]["paraphrase"],
        taught["prompts"]["original"],
        control["prompts"]["statement"],
        control["identity"],
        control["answer"],
    ):
        with pytest.raises(ValueError, match="unauthorized"):
            guard_exposure(plan, allowed + [bad])


def test_curriculum_schedule_replay_ratio_and_matched_challenge():
    schedule = curriculum_schedule(7, 100, 256, 640)
    counts = replay_counts(schedule)
    assert counts["acquire:multi_form"] == 100
    assert counts["consolidate:replay"] == 64
    assert counts["consolidate:interference"] == 192
    assert counts["challenge:replay"] == 160
    assert counts["challenge:interference"] == 480
    assert schedule == curriculum_schedule(7, 100, 256, 640)


def test_evaluate_generalization_targets_are_measurements():
    immediate = {f: (16, 16) for f in SCORED_FORMS}
    delayed = {f: (14, 16) for f in SCORED_FORMS}
    margins = {f: [LN9 + 1] * 16 for f in SCORED_FORMS}
    flags = {f: [(True, False)] * 16 for f in SCORED_FORMS}
    verdict = evaluate_generalization(immediate, delayed, margins, flags)
    assert verdict["all_targets_met"]
    assert verdict["growth_blocker"] is False
    assert verdict["live_routing_earned"] is False
    immediate = {"original": (14, 16), "alternate": (1, 16), "paraphrase": (0, 16)}
    delayed = {f: (0, 16) for f in SCORED_FORMS}
    verdict = evaluate_generalization(immediate, delayed, margins, flags)
    assert not verdict["all_targets_met"]
    assert verdict["corrective_education"]
    assert verdict["targets_met"]["original_exact"]
    assert not verdict["targets_met"]["alternate_exact"]
    assert TARGETS["original_exact"] == 0.80
    assert math.isclose(TARGETS["mean_margin"], math.log(9))


def test_compute_matched_and_cond62_separation():
    adaptive = dict(nll=2.0, mean_passes=2.05, macs_per_token=330000)
    fixed2 = dict(nll=2.1, mean_passes=2.0, macs_per_token=324638)
    verdict = compute_matched_verdict(adaptive, fixed2)
    assert verdict["compute_matched"] and verdict["adaptive_better"]
    adaptive["mean_passes"] = 3.3
    verdict = compute_matched_verdict(adaptive, fixed2)
    assert not verdict["compute_matched"] and not verdict["adaptive_better"]
    arms = cond62_arms()
    assert arms[0]["label"] == "ABSENT"
    assert all(a["label"] == "SIMULATED" for a in arms[1:])
    assert all(a["pooled"] is False for a in arms)


def test_decode_budget_fits_longest_answer_and_respects_host():
    from types import SimpleNamespace
    from scripts.zeref_generalize46 import decode_budget
    plan = {"test": [{"members": [{"identity":"a", "answer":"abcd"}, {"identity":"b", "answer":"abcdefghijklmn"}]}]}
    e = SimpleNamespace(tokenizer=SimpleNamespace(encode=lambda x, add_eos: list(range(len(x) + int(add_eos)))), max_new_tokens=32)
    cap, counts = decode_budget(e, plan)
    assert cap == 17 and counts == {"a": 6, "b": 16}
    e.max_new_tokens = 16
    with pytest.raises(ValueError, match="host cannot fit"):
        decode_budget(e, plan)
