import math
from types import SimpleNamespace

import pytest

torch = pytest.importorskip("torch")
from beastbox.zeref_retention_v1 import (
    ALPHA,
    ETA,
    FAST,
    HORIZON,
    SLOW,
    Native,
    Trace,
    contrast_post,
    dual,
    phase,
    shutter,
)


def test_old_credit_then_wash():
    t = Trace(2)
    a = torch.tensor([1.0, 0.0], dtype=torch.double)
    t.advance(a, a)
    assert t.s.sum() == t.f.sum() == 0 and t.e[0] == 1
    t.advance(1 - a, a / 4)
    assert t.s[0] == ALPHA / 4 and t.f[0] == ETA and t.e[0] == FAST
    assert t.s[0] * SLOW ** (HORIZON - 2) >= 1
    assert SLOW**640 >= 0.5 and SLOW**5120 > 0


def test_load_and_measured_terms():
    x = torch.tensor(0.5)
    args = [x] * 6
    assert shutter(*args) == 0.375
    for i in range(6):
        higher = args.copy()
        higher[i] = torch.tensor(1.0)
        value = shutter(*higher)
        assert value == 0 if i == 3 else value > 0.375
    with pytest.raises(ValueError):
        shutter(x, x, x, x, x, x * math.nan)


def test_capacity_fail_closed():
    with pytest.raises(ValueError):
        dual(torch.ones(3, 3))
    with pytest.raises(ValueError):
        dual(torch.ones(3, 2))


def test_dual_fold_isolation_and_abstention():
    x = torch.eye(4)[:2]
    p = torch.eye(8)[:2]
    net = Native.form(x, p, torch.ones(2), "f" * 64)
    torch.testing.assert_close(x @ net.synapses, p)
    assert net.read(x[None], scope="owner")[2].item() == 0
    assert net.read(torch.eye(4)[None, 2:], scope="owner")[2].item() == 0
    with pytest.raises(ValueError):
        net.forward(None, None, scope="guest")


def test_dual_gap_and_relative_cap():
    w = torch.eye(4)
    m = SimpleNamespace(
        token=SimpleNamespace(weight=w), norm=SimpleNamespace(weight=torch.ones(4))
    )
    h = w[None, :2]
    post, lb, ub = contrast_post(m, h, torch.tensor([[2, 3]]))
    assert (lb <= ub + 1e-6).all()
    x = torch.ones(1, 1)
    net = Native.form(x, post, torch.ones(1), "f" * 64)
    mem = phase(*net.read(x[:, None], scope="owner")[:3], net.sha)
    a, b = (mem.apply(z) for z in (h[:, :1], h[:, 1:]))
    assert (a - h[:, :1]).norm() <= 0.50001 and (b - h[:, 1:]).norm() <= 0.50001
    assert not torch.equal(a - h[:, :1], b - h[:, 1:])


def test_v1_ledger_and_decoding_receipts():
    import json

    from scripts.zeref_gate129_audit import ROOT, aggregate

    assert aggregate() == json.loads((ROOT / "aggregate.json").read_text())
