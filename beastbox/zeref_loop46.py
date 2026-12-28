"""One optional shared Torch block matching #1561. No global hooks, no writable HER54."""

import math
from dataclasses import dataclass

import torch
from torch import nn
from torch.nn import functional as F


def check(ok, why):
    if not ok:
        raise ValueError(why)


def finite(x):
    check(torch.isfinite(x).all(), "nonfinite tensor")
    return x


def macs(d, passes, o=1):
    # Dense matrix MACs. Include the halt projection for every executed pass.
    per = (d + 54) ** 2 + o * (d + 54) + d + 54 + o + 62
    return 2 * d * d + per * passes


def parameters(d, o=1):
    return macs(d, 1, o) + 4 * d + d + 54 + o + 1


def beta(step, opened, maximum=0.001, warm=100):
    check(step >= 0 and warm > 0 and math.isfinite(maximum) and maximum >= 0, "bad warmup")
    if opened is None:
        return 0.0
    check(0 <= opened <= step, "opening step")
    return maximum * min(1.0, (step - opened) / warm)


@dataclass
class Tape:
    h: torch.Tensor
    s: torch.Tensor
    omega: torch.Tensor
    p: torch.Tensor
    depth: torch.Tensor
    cache: tuple
    z: torch.Tensor
    active_counts: tuple = ()

    def expect(self):
        return self.p @ self.p.new_tensor([1, 2, 3, 4])


class Loop46(nn.Module):
    def __init__(self, d=256, o=1):
        super().__init__()
        self.d, self.o = d, o
        for name, shape in dict(
            a_input=(d, d),
            pass_embeddings=(4, d),
            w_hh=(d, d),
            w_hs=(d, 54),
            bias_h=(d,),
            w_sh=(54, d),
            w_ss=(54, 54),
            bias_s=(54,),
            w_oh=(o, d),
            w_os=(o, 54),
            bias_o=(o,),
            halt_w=(d + 54 + o + 62,),
            halt_b=(),
            w_out=(d, d),
        ).items():
            setattr(self, name, nn.Parameter(torch.zeros(shape)))
        # Give the joint recurrence slack. Residual B=I+W_hh.
        with torch.no_grad():
            self.w_hh.fill_diagonal_(-0.25)
            self.w_ss.fill_diagonal_(0.5)

    @torch.no_grad()
    def bound(self):
        # Positive comparison matrix. No reliance on power iteration converging.
        def upper(w):
            a = w.detach().cpu().double().abs()
            return math.sqrt(float(a.sum(0).max()) * float(a.sum(1).max()))

        b = upper(self.w_hh.detach().cpu().double() + torch.eye(self.d, dtype=torch.double))
        u, r, v = map(upper, (self.w_hs, self.w_sh, self.w_ss))
        q = max(b + u, r * (b + u) + v, b * (1 + r), u * (1 + r) + v)
        return q

    @torch.no_grad()
    def guard(self):
        for p in self.parameters():
            finite(p)
        q = self.bound()
        check(q <= 0.999999, "coupled spectral envelope exceeded")
        return q

    def core_grad(self):
        return math.sqrt(
            sum(
                float(p.grad.detach().double().square().sum())
                for n, p in self.named_parameters()
                if n not in ("w_out", "halt_w", "halt_b") and p.grad is not None
            )
        )

    def forward(self, h0, s0, c, mask, *, soft=False, fixed=None, tau=0.99, prior=None):
        """Unpadded B,T,d. Pass snapshots are local mirrors, never base attention inputs."""
        batch, t, d = h0.shape
        check(
            d == self.d
            and s0.shape == (batch, t, 54)
            and c.shape == mask.shape == (batch, 62)
            and mask.dtype == torch.bool,
            "shape/mask",
        )
        check(
            0 < tau <= 1 and fixed in (None, 1, 2, 4) and (prior is None or 0 < prior < 1),
            "depth",
        )
        check(
            (finite(c).abs() <= 1).all() and (c[~mask] == 0).all(),
            "cond62 bounds or absent slot",
        )
        check((finite(s0).abs() <= 1).all(), "Trinity bounds")
        self.guard()
        origin = finite(h0).reshape(-1, d)
        h = origin
        s = s0.reshape(-1, 54)
        o = h.new_zeros(len(h), self.o)
        cond = (c * mask).to(h)[:, None, :].expand(batch, t, 62).reshape(-1, 62)
        ah = F.linear(origin, self.a_input)
        survival = h.new_ones(len(h))
        active = torch.arange(len(h), device=h.device)
        depth = torch.zeros_like(survival, dtype=torch.long)
        masses, cache, logits, active_counts = [], [], [], []
        for k in range(1, 5):
            active_counts.append(int(active.numel()))
            mass = torch.zeros_like(survival)
            full_z = torch.zeros_like(survival)
            if active.numel():
                i = active
                x = h[i] + ah[i] + self.pass_embeddings[k - 1]
                a = torch.tanh(x + F.linear(x, self.w_hh) + F.linear(s[i], self.w_hs, self.bias_h))
                b = torch.tanh(F.linear(s[i], self.w_ss) + F.linear(a, self.w_sh, self.bias_s))
                y = torch.tanh(F.linear(a, self.w_oh) + F.linear(b, self.w_os, self.bias_o))
                h, s, o = (old.index_copy(0, i, new) for old, new in ((h, a), (s, b), (o, y)))
                norm = a * torch.rsqrt(a.square().mean(-1, keepdim=True) + 1e-8)
                feat = torch.cat((norm, b, y, cond[i]), -1)
                z = finite(feat @ self.halt_w + self.halt_b)
                full_z = full_z.index_copy(0, i, z)
                lam = z.sigmoid() if prior is None else torch.full_like(z, prior)
                if fixed:
                    stop = torch.full_like(z, k == fixed, dtype=torch.bool)
                    take = stop.to(z.dtype)
                else:
                    tail = survival[i] * (1 - lam)
                    stop = torch.full_like(z, k == 4, dtype=torch.bool)
                    if not soft:
                        stop = stop | (1 - tail >= tau)
                    take = torch.where(stop, survival[i], survival[i] * lam)
                    survival = survival.index_copy(0, i, tail)
                mass = mass.index_copy(0, i, take)
                depth[i] = k
                active = i[~stop]
            masses.append(mass)
            logits.append(full_z)
            # K and V are identity views of h. index_copy above is out of place.
            cache.append((h, h, s, o))
        p = torch.stack(masses, -1)
        check(sum(active_counts) == int(depth.sum()), "executed row accounting")
        check(torch.allclose(p.sum(-1), torch.ones_like(survival), atol=1e-6), "mass")
        if soft:

            def mix(slot, base=0):
                return sum(p[:, j, None] * (row[slot] - base) for j, row in enumerate(cache))

            delta, s, o = mix(0, origin), mix(2), mix(3)
        else:
            delta = h - origin
        out = origin + F.linear(finite(delta), self.w_out)
        return Tape(
            finite(out).view_as(h0),
            finite(s).view_as(s0),
            finite(o).reshape(batch, t, -1),
            p.reshape(batch, t, 4),
            depth.view(batch, t),
            tuple(cache),
            torch.stack(logits, -1).reshape(batch, t, 4),
            tuple(active_counts),
        )


def intervention(c, mask, variant):
    # Rotate whole rows when possible. Hold the base condition fixed.
    if variant == "correct":
        return c, mask
    if variant == "zero":
        return c * 0, torch.zeros_like(mask)
    check(
        variant == "shuffled"
        and len(c) > 1
        and (not torch.equal(c, c.roll(1, 0)) or not torch.equal(mask, mask.roll(1, 0))),
        "need nonconstant matched rows",
    )
    return c.roll(1, 0), mask.roll(1, 0)


class Route(nn.Module):
    """Request-owned native adapter. Caller never supplies a guest's KV to another request."""

    def __init__(
        self,
        base,
        loop,
        c,
        mask,
        mode="shadow",
        *,
        fixed=None,
        variant="correct",
        prior=None,
        tau=0.99,
        commit_hebbian=True,
    ):
        super().__init__()
        check(mode in ("off", "shadow", "fit", "fit_hard", "live"), "route")
        check(type(commit_hebbian) is bool, "commit flag")
        check(
            len(base.blocks) == 46
            and base.config.d_model == loop.d
            and base.config.cond54_direct
            and base.config.hebbian
            and (base.state_width, base.cond_width, base.config.hebbian_dim) == (54, 62, 32),
            "house",
        )
        self.base, self.loop, self.mode = base, loop, mode
        self.config = base.config
        self.c, self.mask = c.clone(), mask.clone()
        self.variant, self.fixed, self.prior, self.tau = variant, fixed, prior, tau
        self.session = object()
        self.last = None
        self.commit_hebbian = commit_hebbian
        self.writes = self.total_passes = self.counterfactual_positions = 0
        self.executed_histogram = [0] * 4
        self.peak_loop_cache_bytes = 0

    def forward(
        self,
        ids,
        *,
        past_key_values=None,
        use_cache=False,
        targets=None,
        control_vector=None,
    ):
        check(control_vector is None, "use cond62 only")
        check(
            self.mode not in ("fit", "fit_hard") or (past_key_values is None and not use_cache),
            "fit without cache",
        )
        check(
            self.commit_hebbian or (past_key_values is None and not use_cache),
            "counterfactual scoring may not expose or consume a persistent cache",
        )
        if past_key_values is not None:
            check(
                all(row.get("loop_session") is self.session for row in past_key_values),
                "foreign cache",
            )

        def boundary(h, s):
            c, m = intervention(self.c, self.mask, self.variant)
            self.last = self.loop(
                h,
                s,
                c,
                m,
                soft=self.mode == "fit",
                fixed=self.fixed,
                prior=self.prior,
                tau=self.tau,
            )
            hist = torch.bincount(self.last.depth.detach().flatten(), minlength=5)[1:].tolist()
            self.executed_histogram = [a + b for a, b in zip(self.executed_histogram, hist)]
            self.total_passes += sum(self.last.active_counts)
            # Count unique backing storage, including carried snapshots, without counting K/V aliases twice.
            stores = {
                x.untyped_storage().data_ptr(): x.untyped_storage().nbytes() for row in self.last.cache for x in row
            }
            self.peak_loop_cache_bytes = max(self.peak_loop_cache_bytes, sum(stores.values()))
            return (h if self.mode == "shadow" else self.last.h), dict(
                loop46=self.mode, depth=self.last.depth.detach(), label="DERIVED"
            )

        out = self.base(
            ids,
            targets=targets,
            condition54=self.c,
            past_key_values=past_key_values,
            use_cache=use_cache,
            loop46=None if self.mode == "off" else boundary,
        )
        finite(out["logits"])
        if use_cache:
            for row in out["past_key_values"]:
                row["loop_session"] = self.session
            finite(out["past_key_values"][-1]["hebbian_fast"])
        if self.commit_hebbian:
            self.writes += ids.numel()
        else:
            self.counterfactual_positions += ids.numel()
        return out


def hebbian_trace(memory, x, fast=None):
    """Independent audit of the existing update. Never applies a second model write."""
    with torch.no_grad():
        v, k = (torch.tanh(proj(memory.norm(x))) for proj in (memory.v, memory.k))
        f = x.new_zeros(len(x), k.shape[-1], k.shape[-1]) if fast is None else fast
        for a, b in zip(v.unbind(1), k.unbind(1)):
            raw = memory.decay * f + memory.rate * torch.einsum("bi,bj->bij", a, b)
            scale = raw.flatten(1).norm(dim=-1).clamp(min=1.0)[:, None, None]
            nxt = raw / scale
            yield dict(intended=raw - f, applied=nxt - f, capped=scale > 1, after=nxt)
            f = nxt
