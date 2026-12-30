"""Regression for a retained early snapshot followed by discarded optimizer updates."""
from pathlib import Path

import pytest

from scripts.zeref_kept_optimizer import capture, restore


@pytest.mark.parametrize("kind", ["raw", "ema"])
def test_retained_prefix(kind):
    torch = pytest.importorskip("torch")
    w = torch.nn.Parameter(torch.tensor([0.35]))
    opt = torch.optim.AdamW([w], lr=0.01)
    gen = torch.Generator().manual_seed(51)

    def update():
        opt.zero_grad()
        (w - torch.rand(1, generator=gen)).square().backward()
        opt.step()

    update()
    prefix = {"applied": 1, "attempted": 2, "kind": kind}
    rng = {"torch": torch.get_rng_state()}
    saved = capture(opt, gen, rng, **prefix)
    weight = w.detach().clone()
    moment = opt.state[w]["exp_avg"].clone()
    update()
    expected = w.detach().clone()
    update()
    assert opt.state[w]["step"] == 3
    with pytest.raises(ValueError, match="prefix"):
        restore(opt, gen, saved, attempted=4, applied=3, kind=kind)
    with torch.no_grad():
        w.copy_(weight)
    rec = restore(opt, gen, saved, **prefix)
    assert rec["data_rng_equal"] and rec["entries"] == 1
    assert torch.equal(opt.zeref_kept_rng["torch"], rng["torch"])
    assert opt.state[w]["step"] == 1
    assert torch.equal(opt.state[w]["exp_avg"], moment)
    update()
    assert torch.equal(w, expected)


def test_split_checkpoint_keeps_candidate_rng():
    code = (Path(__file__).parents[1] / "scripts/zeref_continuation_006.py").read_text()
    assert 'capture(opt,g,rng_state(),attempted=n+1,applied=applied,kind=kind)' in code
    assert 'restore(opt,g,best[5]' in code
    assert 'opt.zeref_kept_rng=st["kept_rng"]' in code
    assert '"rng":getattr(opt,"zeref_kept_rng",rng_state())' in code
