import math

import pytest
import torch

from scripts.zeref_consolidate46 import audit_plan, design, support_pairs, ReplaySchedule, Cache, optimizer, train_step
from scripts.zeref_loop46 import Chain
from beastbox.zeref_loop46 import Loop46
from tests.test_zeref_acquire46 import mini


def test_split_template_and_exposure_contract():
    p = design(460153, 8)
    a = audit_plan(p)
    assert a["split_intersections"] == 0 and all(x["max_trigram_jaccard"] < 0.5 for x in a["template_pairs"])
    assert len(support_pairs(p, "train")) == 8 and len(support_pairs(p, "test")) == 4
    taught = {r["identity"] for pair in support_pairs(p, "test") for r in pair}
    assert len(taught) == 8 and all(
        r["taught"] == (r["identity"] in taught) for pair in p["test"] for r in pair["members"]
    )
    p["test"][0]["members"][0]["answer"] = p["train"][0]["members"][0]["answer"]
    with pytest.raises(ValueError, match="overlap"):
        audit_plan(p)


def test_replay_spacing_and_no_scored_control(tmp_path):
    schedule = ReplaySchedule(4, "geometric")
    seen = []
    for i in range(1, 33):
        k, old, new, dose = schedule.select(i * 8)
        seen.append(k)
        assert new - i * 8 == 4 * 2 ** min(5, dose - 1)
    assert set(seen) == set(range(4))
    p = design(2, 8)
    e = mini()
    loop = Loop46(16)
    opt = optimizer(loop)
    cache = Cache(e)
    chain = Chain(tmp_path / "events.jsonl")
    a, b = support_pairs(p, "train")[0]
    opened, ok = train_step(e, loop, opt, cache, (a, b), 0, 1, 0, None, chain, "multi_train", 0.75)
    assert ok and chain.count == 1
    control = next(r for r in p["test"][0]["members"] if not r["taught"])
    with pytest.raises(ValueError, match="support"):
        train_step(e, loop, opt, cache, (a, control), 0, 0, 1, opened, chain, "support_exposure", 0.75)


def test_bounded_cross_form_distribution_consistency():
    from scripts.zeref_acquire46 import form_js

    a = torch.tensor([[[2.0, 0.0], [0.0, 2.0]]], requires_grad=True)
    b = torch.tensor([[[0.0, 2.0], [2.0, 0.0]]], requires_grad=True)
    y = torch.tensor([[0, 1]])
    v = form_js(a, y, b, y)
    assert 0 < float(v) < math.log(2)
    assert float(form_js(a, y, a, y)) == pytest.approx(0, abs=1e-7)
    v.backward()
    assert a.grad.abs().sum() > 0 and b.grad.abs().sum() > 0
    with pytest.raises(ValueError, match="same answer"):
        form_js(a, y, b, y.flip(1))


def test_suffix_replay_receipt_and_no_counterfactual_commit():
    from scripts.zeref_acquire46 import train_pair

    e = mini()
    loop = Loop46(16)
    opt = optimizer(loop)
    cache = Cache(e)
    a, b = support_pairs(design(731, 8), "train")[0]
    _, row = train_pair(e, loop, cache.pair(a, b, 0, 1), opt, 0, None, None, suffix_weight=2, project_guard=True)
    assert row["accepted"] and 0 <= row["suffix_bounded_ce"] <= 20 and row["counterfactual_committed_writes"] == 0
