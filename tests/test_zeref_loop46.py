from types import SimpleNamespace
import pytest
import torch
from beastbox.dynamic_loop_shadow import run_dynamic_loop_shadow, DynamicLoopWeights
from beastbox.zeref_loop46 import (
    Loop46,
    Route,
    beta,
    hebbian_trace,
    parameters,
    macs,
    intervention,
)
from models.rawrphos.architecture.model import RawrphosConfig, RawrphosLM
from scripts.zeref_loop46 import (
    Chain,
    canonical,
    condition,
    digest,
    load_sidecar,
    preflight,
    save_sidecar,
)
from scripts.zeref_recall46 import decide, design, train_one


@pytest.fixture
def sample():
    torch.manual_seed(46)
    return (
        Loop46(8).double(),
        torch.randn(2, 3, 8, dtype=torch.double) * 0.3,
        torch.rand(2, 3, 54, dtype=torch.double),
        torch.rand(2, 62, dtype=torch.double),
        torch.ones(2, 62, dtype=torch.bool),
    )


@pytest.fixture
def base():
    torch.manual_seed(125)
    return (
        RawrphosLM(
            RawrphosConfig(
                n_layers=46,
                n_heads=2,
                d_model=16,
                vocab_size=64,
                state_mode="tri",
                cond54=True,
                cond54_direct=True,
                cond_extra_dim=8,
                hebbian=True,
            )
        )
        .eval()
        .requires_grad_(False)
    )


def test_default_and_compute(sample):
    loop, h, s, c, m = sample
    for soft in (True, False):
        out = loop(h, s, c, m, soft=soft)
        assert torch.equal(h, out.h)
        assert out.p[0, 0].tolist() == [0.5, 0.25, 0.125, 0.125]
        assert (out.expect() == 1.875).all() and (out.depth == 4).all()
    assert sum(p.numel() for p in Loop46().parameters()) == parameters(256) == 229191
    assert macs(256, 4) == 518204
    for k in (1, 2, 4):
        out = loop(h, s, c, m, fixed=k)
        assert (out.expect() == k).all() and (out.depth == k).all()


@pytest.mark.parametrize("soft", [True, False])
def test_shadow_reference(sample, soft):
    loop, h, s, c, m = sample
    with torch.no_grad():
        for p in loop.parameters():
            p.add_(torch.randn_like(p) * 0.002)
    weights = DynamicLoopWeights(**{k: p.tolist() for k, p in loop.named_parameters()})
    out = loop(h, s, c, m, soft=soft)
    ref = run_dynamic_loop_shadow(
        h[0, 0].tolist(),
        s[0, 0].tolist(),
        c[0].tolist(),
        weights,
        phase="training" if soft else "inference",
    )
    for x, y in [(out.h, ref.state), (out.s, ref.trinity), (out.omega, ref.omega)]:
        torch.testing.assert_close(x[0, 0], x.new_tensor(y), rtol=1e-12, atol=1e-12)


def test_open_and_ponder(sample):
    loop, h, s, c, m = sample
    c.requires_grad_()
    out = loop(h, s, c, m, soft=True)
    out.h.sum().backward()
    delta = sum(
        out.p[:, :, k, None] * (out.cache[k][0].view_as(h) - h) for k in range(4)
    )
    torch.testing.assert_close(loop.w_out.grad, delta.sum((0, 1)).expand(8, 8))
    assert all(
        p.grad is None or not p.grad.any()
        for n, p in loop.named_parameters()
        if n != "w_out"
    )
    assert c.grad.abs().sum() == 0
    with torch.no_grad():
        loop.w_out.add_(loop.w_out.grad, alpha=-0.01)
    loop.zero_grad()
    loop(h, s, c, m, soft=True).h.sum().backward()
    for p in (loop.halt_w, loop.a_input, loop.w_hh, loop.pass_embeddings):
        assert p.grad.norm() > 0
    assert (
        loop.core_grad() > 0
        and beta(0, None) == beta(1, 1) == 0
        and beta(101, 1) == 0.001
    )
    loop.zero_grad()
    loop(h, s, c, m, soft=True).expect().mean().backward()
    assert loop.halt_b.grad.item() == pytest.approx(-0.6875)


def test_cond_gradient_and_mixed_cache(sample):
    loop, h, s, c, m = sample
    c.zero_()
    c[0, 12] = 1.0
    with torch.no_grad():
        loop.halt_w[-62 + 12] = 6.0
    c.requires_grad_()
    out = loop(h, s, c, m)
    assert out.depth[:, 0].tolist() == [1, 4]
    for row in out.cache[1:]:
        for x, y in zip(row, out.cache[0]):
            assert torch.equal(x[:3], y[:3])
    e = loop(h, s, c, m, soft=True).expect()
    e[:, 0].sum().backward()
    assert c.grad[1, 12].item() == pytest.approx(-0.6875 * 6)
    assert e[0, 0] < e[1, 0]
    a, b = intervention(c, m, "shuffled")
    assert torch.equal(loop(h, s, a, b).depth, out.depth.flip(0))
    assert (loop(h, s, *intervention(c, m, "zero")).depth == 4).all()
    m[0, 12] = False
    with pytest.raises(ValueError):
        loop(h, s, c, m)


def test_joint_guard_and_mismatch(sample):
    loop, h, s, c, m = sample
    with torch.no_grad():
        loop.w_out.fill_diagonal_(0.125)
    x = loop(h, s, c, m, soft=True)
    y = loop(h, s, c, m)
    rhs = (
        sum(
            x.p[:, :, j] * (row[0].view_as(h) - y.cache[-1][0].view_as(h)).norm(dim=-1)
            for j, row in enumerate(x.cache)
        )
        * 0.125
    )
    assert ((x.h - y.h).norm(dim=-1) <= rhs + 1e-12).all()
    with torch.no_grad():
        loop.w_hh.fill_diagonal_(0.2)
    with pytest.raises(ValueError):
        loop.guard()
    with torch.no_grad():
        loop.w_hh.fill_diagonal_(-0.25)
        loop.w_hs.fill_(0.03)
    with pytest.raises(ValueError):
        loop.guard()


def test_real_boundary_cache_and_rollback(base):
    loop = Loop46(16)
    c = torch.zeros(1, 62)
    with torch.no_grad():
        loop.w_out.fill_diagonal_(0.3)
    preflight(base, loop, c, c.bool())
    order = []
    handles = [
        base.blocks[-1].register_forward_hook(lambda *_: order.append("46")),
        loop.register_forward_hook(lambda *_: order.append("loop")),
        base.hebbian.register_forward_hook(lambda *_: order.append("Hebbian")),
    ]
    ids = torch.tensor([[1, 4, 8, 9]])
    route = Route(base, loop, c, c.bool(), "live")
    out = route(ids, use_cache=True)
    assert order == ["46", "loop", "Hebbian"]
    for handle in handles:
        handle.remove()
    assert not torch.equal(out["logits"], base(ids)["logits"])
    assert route.writes == 4 and route.total_passes == 16
    audit = list(hebbian_trace(base.hebbian, route.last.h))
    assert len(audit) == 4
    assert torch.equal(audit[-1]["after"], out["past_key_values"][-1]["hebbian_fast"])
    with pytest.raises(ValueError):
        Route(base, loop, c, c.bool())(ids, past_key_values=out["past_key_values"])


def test_cap(base):
    mem = base.hebbian
    x = torch.ones(1, 3, 16)
    with torch.no_grad():
        mem.k.weight.fill_(1)
        mem.v.weight.fill_(1)
    rows = list(hebbian_trace(mem, x))
    assert rows[0]["capped"].all()
    assert rows[0]["applied"].norm() <= 1.000001
    assert rows[0]["intended"].norm() > 1.0
    assert torch.equal(rows[-1]["after"], mem(x)[1])


def test_fit_on_frozen_native(base):
    loop = Loop46(16)
    opt = torch.optim.SGD(loop.parameters(), lr=0.002)
    c = torch.zeros(1, 62)
    e = SimpleNamespace(
        model=base, tokenizer=SimpleNamespace(encode=lambda *a, **k: [1, 2, 3])
    )
    opened = None
    for step in range(3):
        opened, row = train_one(e, loop, opt, step, opened, "a", "b", c, c.bool())
        assert row["beta"] == pytest.approx(1e-5 if step == 2 else 0)
    assert opened == 1 and all(p.grad is None for p in base.parameters())


def test_chain_and_sidecar(tmp_path):
    file = tmp_path / "chain"
    log = Chain(file)
    head = log.append(dict(t=1))
    log = Chain(file, head)
    head = log.append(dict(t=2))
    file.write_bytes(file.read_bytes().replace(b'"t":1', b'"t":8'))
    with pytest.raises(ValueError):
        Chain(file, head)
    weights = tmp_path / "loop"
    sha = save_sidecar(Loop46(), weights, head, 2)
    assert load_sidecar(weights, sha).guard() == 0.75
    with pytest.raises(ValueError):
        load_sidecar(weights, "f" * 64)


def test_one_contract_zero_freshness_and_guest():
    v = [0.0] * 54
    record = dict(
        schema="zeref-onyxx-layer-cycle/v1",
        chain_verified=True,
        generated_at_utc=100.0,
        her54=dict(
            schema="zeref-her54-bridge/v1",
            simulated=True,
            hardware_jobs_submitted=0,
            output_condition54=v,
            output_condition54_sha256=digest(canonical(v)),
        ),
    )
    blob = canonical(record)
    for scope in ("owner", "training"):
        c, m, meta = condition(scope, 105.0, blob, digest(blob))
        assert not c.any() and m[0, 12:18].all()
        assert (
            meta["source"]["blocks"]["her54_body"]["semantics"] == "her54_body_derived"
        )
    assert not condition("guest", 105.0)[1].any()
    for scope, t in [("guest", 105.0), ("owner", 99.0), ("owner", 100000.0)]:
        with pytest.raises(ValueError):
            condition(scope, t, blob, digest(blob))
    v[13] = 0.25
    with pytest.raises(ValueError):
        condition("owner", 105.0, canonical(record), digest(canonical(record)))


def test_decision():
    assert design(12) == design(12)
    assert decide([[True, False]] * 52 + [[False, False]] * 12)["qualified"]
    assert not decide([[True, False]] * 51 + [[False, False]] * 13)["qualified"]
    assert not decide([[True, True]] * 64)["qualified"]
    assert decide([[False, False]] * 64)["p_one_sided"] == 1
    with pytest.raises(ValueError):
        decide([])
