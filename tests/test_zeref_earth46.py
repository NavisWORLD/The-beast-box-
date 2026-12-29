import pytest
import torch

from beastbox.zeref_loop46 import Loop46, macs
from scripts.zeref_earth46 import QUERIES, TRAIN, plan, schedule, training_keys
from scripts.zeref_earth46_copy import design
from scripts.zeref_earth46_export import ActiveStep
from scripts.zeref_earth46_probe import query
from scripts.zeref_earth46_score import report, restore


def test_disjoint():
    groups = plan(816)
    pairs = [member for group in groups.values() for p in group for member in p]
    assert len({n for n, _ in pairs}) == len({a for _, a in pairs}) == 64
    keys = training_keys(groups, schedule())
    prompts, answers = map(set, zip(*keys))
    assert not set(TRAIN) & set(QUERIES)
    for name, answer in pairs:
        assert query(name) not in prompts
        assert all(f.format(name) not in prompts for f in QUERIES)
        if (name, answer) not in pairs[:16]:
            assert answer not in answers
            assert not any(name in q for q in prompts)
    extra, labels = design()
    assert not set(labels) & {a for _, a in pairs}
    assert all(ans in answers for p in extra for _, ans in p)
    assert len(schedule()) == 176


@pytest.mark.parametrize("tau", [0.01, 0.72, 0.9999])
def test_compact_boundary_and_mask(tau):
    torch.manual_seed(8)
    net = Loop46()
    with torch.no_grad():
        net.w_out.normal_(0, 0.01)
        net.halt_w.normal_(0, 0.05)
        h = torch.randn(1, 24, 256)
        s = torch.rand(1, 24, 54)
        z = torch.zeros(1, 62)
        t = net(h, s, z, z.bool(), tau=tau)
        out, j = ActiveStep(None, net, tau).boundary(h, s, z)
        torch.testing.assert_close(t.h, out)
        assert torch.equal(t.depth, j)
        assert sum(t.active_counts) == int(j.sum())
        if tau == 0.01:
            assert t.active_counts == (24, 0, 0, 0)
        assert macs(256, 2) == 324638


def test_refuse_missing_or_foreign_weight_receipt(tmp_path):
    (tmp_path / "0.json").write_text('{"pin":"foreign"}')
    with pytest.raises(ValueError):
        restore(tmp_path, 0)


def test_no_empty_or_unequal_pairing():
    with pytest.raises(ValueError):
        report([{"tag": "alternate", "split": "support", "exact": True}])
