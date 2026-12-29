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


def ramp(step, opened, maximum, warm):
    check(
        step >= 0 and warm > 0 and math.isfinite(maximum) and maximum >= 0, "bad warmup"
    )
    if opened is None:
        return 0.0
    check(0 <= opened <= step, "opening step")
    return maximum * min(1.0, (step - opened) / warm)


def beta(step, opened, maximum=0.001, warm=100):
    return ramp(step, opened, maximum, warm)


# Selective binding plus adaptive inference objective. This section adds no
# parameters and no routing default. It only scores branches that the caller
# runs through the existing Loop46 boundary above layer 46.
LN9 = math.log(9.0)
OBJECTIVE_DEFAULTS = dict(
    alpha_max=0.1, beta_max=0.001, gamma=1.0, temperature=0.5, warm=100
)
TARGETS = dict(
    mean_margin=LN9,
    margin_ci_lower=0.0,
    immediate_exact=0.80,
    taught_control_p=0.01,
    paraphrase_exact=0.70,
    delayed_fraction_of_immediate=0.80,
)


def objective_coeffs(step, opened, acquired=None, *, alpha_max=0.1, beta_max=0.001, warm=100):
    """Alpha warms up only after W_o and core gradient opening. Ponder beta
    warms up only after acquisition is measurable on development margins."""
    alpha = ramp(step, opened, alpha_max, warm)
    if acquired is None or opened is None:
        ponder = 0.0
    else:
        check(opened <= acquired <= step, "acquisition step")
        ponder = ramp(step, acquired, beta_max, warm)
    return dict(alpha=alpha, beta=ponder)


def swap_margin(own_nll, swap_nll):
    """M = NLL(swapped answer) - NLL(own answer), summed over answer tokens.
    M = ln 9 means the own answer is 9 times as probable as the swapped one."""
    check(own_nll.shape == swap_nll.shape and own_nll.ndim >= 1, "margin shape")
    return finite(swap_nll) - finite(own_nll)


def binding_loss(own_nll, swap_nll, alpha, temperature=0.5):
    check(
        math.isfinite(alpha) and alpha >= 0 and math.isfinite(temperature) and temperature > 0,
        "binding coefficients",
    )
    margin = swap_margin(own_nll, swap_nll)
    return alpha * temperature * F.softplus((LN9 - margin) / temperature).mean()


def total_objective(
    soft_ce,
    hard_ce,
    own_nll,
    swap_nll,
    expected_depth,
    *,
    step,
    opened,
    acquired=None,
    gamma=1.0,
    alpha_max=0.1,
    beta_max=0.001,
    warm=100,
    temperature=0.5,
):
    """Soft CE plus gamma times hard-path CE plus binding plus ponder.
    The hard branch is run with soft=False, so its stopping depth J is a
    detached Boolean decision and no gradient reaches the halt head from
    hard CE. Soft CE retains the halt gradient. Counterfactual branches
    (swap, hard) must be run without cache so they commit no Hebbian write."""
    check(math.isfinite(gamma) and gamma >= 0, "gamma")
    for value in (soft_ce, hard_ce, expected_depth):
        check(value.ndim == 0, "scalar objective term")
        finite(value)
    coeffs = objective_coeffs(
        step, opened, acquired, alpha_max=alpha_max, beta_max=beta_max, warm=warm
    )
    bind = binding_loss(own_nll, swap_nll, coeffs["alpha"], temperature)
    ponder = coeffs["beta"] * expected_depth
    total = soft_ce + gamma * hard_ce + bind + ponder
    margin = swap_margin(own_nll, swap_nll)
    return dict(
        total=finite(total),
        soft_ce=soft_ce,
        hard_ce=hard_ce,
        binding=bind,
        ponder=ponder,
        alpha=coeffs["alpha"],
        beta=coeffs["beta"],
        gamma=gamma,
        mean_margin=float(margin.detach().mean()),
        margins=[float(x) for x in margin.detach().flatten()],
    )


def margin_stats(margins):
    values = [float(x) for x in margins]
    check(len(values) >= 2 and all(math.isfinite(x) for x in values), "margins")
    n = len(values)
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / (n - 1)
    se = math.sqrt(var / n)
    lower = mean - 1.96 * se
    return dict(
        n=n,
        mean=mean,
        se=se,
        ci95_lower=lower,
        ci95_upper=mean + 1.96 * se,
        fraction_at_ln9=sum(x >= LN9 for x in values) / n,
        acquisition_measurable=lower > 0,
        target_met=mean >= LN9 and lower > 0,
    )


def paired_p(pairs):
    wins = sum(1 for a, b in pairs if a and not b)
    losses = sum(1 for a, b in pairs if b and not a)
    d = wins + losses
    if d == 0:
        return 1.0, wins, losses
    p = sum(math.comb(d, k) for k in range(wins, d + 1)) / (2**d)
    return p, wins, losses


def evaluate_targets(margins, immediate, paraphrase, delayed, pairs):
    """Preregistered targets as measurements. A miss triggers corrective
    education and is never a growth, promotion or wake blocker."""
    for hits, n in (immediate, paraphrase, delayed):
        check(n > 0 and 0 <= hits <= n, "exact counts")
    check(len(pairs) > 0 and all(len(r) == 2 for r in pairs), "pairs")
    stats = margin_stats(margins)
    p, wins, losses = paired_p([(bool(a), bool(b)) for a, b in pairs])
    imm = immediate[0] / immediate[1]
    para = paraphrase[0] / paraphrase[1]
    late = delayed[0] / delayed[1]
    met = dict(
        mean_margin=stats["mean"] >= LN9,
        margin_ci_lower=stats["ci95_lower"] > 0,
        immediate_exact=imm >= TARGETS["immediate_exact"],
        taught_control_p=p < TARGETS["taught_control_p"],
        paraphrase_exact=para >= TARGETS["paraphrase_exact"],
        delayed=imm > 0 and late >= TARGETS["delayed_fraction_of_immediate"] * imm,
    )
    return dict(
        margin=stats,
        immediate_rate=imm,
        paraphrase_rate=para,
        delayed_rate=late,
        p_one_sided=p,
        discordant_wins=wins,
        discordant_losses=losses,
        targets_met=met,
        all_targets_met=all(met.values()),
        corrective_education=not all(met.values()),
        growth_blocker=False,
    )


def assert_disjoint(**groups):
    names = list(groups)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            overlap = set(groups[a]) & set(groups[b])
            check(not overlap, f"split overlap {a}/{b}: {len(overlap)}")
    return True


def guard_training_associations(association_ids, scored_ids):
    """Binding training uses training associations only. Scored, dev-target
    and test prompts or association ids must never enter a training step."""
    overlap = set(association_ids) & set(scored_ids)
    check(not overlap, f"scored item in training: {sorted(map(str, overlap))[:4]}")
    return True


def copy_audit(rows):
    """Flag any row whose answer appears verbatim in its prompt or context.
    A flagged row is a copy leak, not evidence of binding."""
    leaks = []
    for i, row in enumerate(rows):
        answer = str(row["answer"]).strip()
        hay = str(row.get("prompt", "")) + "\n" + str(row.get("context", ""))
        if answer and answer in hay:
            leaks.append(i)
    return dict(rows=len(rows), leaks=leaks, clean=not leaks)


def arm_plan(d=256):
    """Compute-matched comparison arms. Adaptive is matched after the run to
    the fixed arm nearest its measured executed MACs per token, and both
    neighbours are reported. Bypass has zero extra MACs by construction and
    is disclosed as unmatched, never silently treated as matched."""
    return [
        dict(name="bypass", mode="off", fixed=None, macs_per_token=0, matched=False),
        dict(name="ordinary", mode="live", fixed=1, macs_per_token=macs(d, 1), matched=True),
        dict(name="fixed2", mode="live", fixed=2, macs_per_token=macs(d, 2), matched=True),
        dict(name="fixed4", mode="live", fixed=4, macs_per_token=macs(d, 4), matched=True),
        dict(name="adaptive", mode="live", fixed=None, macs_per_token=None, matched="measured"),
    ]


def ablation_plan():
    """One factor changed per arm. Bottleneck arms zero one narrow channel
    at a time: Omega width, Trinity state, or the cond62 halt slice."""
    return [
        dict(name="cond62_correct", change="variant=correct"),
        dict(name="cond62_shuffled", change="variant=shuffled, batched rows only"),
        dict(name="cond62_zero", change="variant=zero"),
        dict(name="no_binding", change="alpha_max=0"),
        dict(name="no_hard_path", change="gamma=0"),
        dict(name="no_ponder", change="beta_max=0"),
        dict(name="halt_frozen", change="halt_w and halt_b excluded from optimizer"),
        dict(name="omega_bottleneck", change="omega readout zeroed after training"),
        dict(name="trinity_bottleneck", change="s0 zeroed at the boundary"),
        dict(name="cond62_halt_bottleneck", change="halt_w cond62 slice zeroed"),
    ]


@dataclass
class Tape:
    h: torch.Tensor
    s: torch.Tensor
    omega: torch.Tensor
    p: torch.Tensor
    depth: torch.Tensor
    cache: tuple
    z: torch.Tensor
    executed: int = 0
    active_counts: tuple = ()

    def expect(self):
        return self.p @ self.p.new_tensor([1, 2, 3, 4])


def paired_budget(lam, tau):
    """Shadow batch only. Two stops at 1 finance one 4, with everyone else at 2."""
    check(lam.ndim == 1 and 0 < tau <= 1 and ((lam >= 0) & (lam <= 1)).all(), "hazard")
    order = torch.argsort(lam, stable=True)
    groups = min(len(order) // 3, int((lam >= tau).sum()) // 2, int((lam < tau).sum()))
    depth = torch.full_like(order, 2)
    if groups:
        depth[order[:groups]] = 4
        depth[order[-2 * groups :]] = 1
    check(int(depth.sum()) == 2 * len(order), "budget")
    return depth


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

        b = upper(
            self.w_hh.detach().cpu().double() + torch.eye(self.d, dtype=torch.double)
        )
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

    def forward(
        self,
        h0,
        s0,
        c,
        mask,
        *,
        soft=False,
        fixed=None,
        tau=0.99,
        prior=None,
        matched=False,
    ):
        """Unpadded B,T,d. Pass snapshots are local mirrors, never base attention inputs."""
        batch, t, d = h0.shape
        if matched:
            check(
                t == 1
                and not soft
                and fixed is None
                and prior is None
                and not torch.is_grad_enabled(),
                "matched comparison requires concurrent single positions under no_grad",
            )
        check(
            d == self.d
            and s0.shape == (batch, t, 54)
            and c.shape == mask.shape == (batch, 62)
            and mask.dtype == torch.bool,
            "shape/mask",
        )
        check(
            0 < tau <= 1
            and fixed in (None, 1, 2, 4)
            and (prior is None or 0 < prior < 1),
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
                a = torch.tanh(
                    x + F.linear(x, self.w_hh) + F.linear(s[i], self.w_hs, self.bias_h)
                )
                b = torch.tanh(
                    F.linear(s[i], self.w_ss) + F.linear(a, self.w_sh, self.bias_s)
                )
                y = torch.tanh(
                    F.linear(a, self.w_oh) + F.linear(b, self.w_os, self.bias_o)
                )
                h, s, o = (
                    old.index_copy(0, i, new) for old, new in ((h, a), (s, b), (o, y))
                )
                norm = a * torch.rsqrt(a.square().mean(-1, keepdim=True) + 1e-8)
                feat = torch.cat((norm, b, y, cond[i]), -1)
                z = finite(feat @ self.halt_w + self.halt_b)
                full_z = full_z.index_copy(0, i, z)
                lam = z.sigmoid() if prior is None else torch.full_like(z, prior)
                if matched:
                    if k == 1:
                        allocation = paired_budget(lam, tau)
                    stop = allocation[i] == k
                    take = stop.to(z.dtype)
                elif fixed:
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
        executed = sum(active_counts)
        if soft and fixed is None:
            check(executed == 4 * len(origin), "soft execution count")
        else:
            # The controller gathers only active rows each pass, so stopped
            # tokens are skipped, never computed then selected away.
            check(executed == int(depth.sum()), "hard execution count")
        p = torch.stack(masses, -1)
        check(torch.allclose(p.sum(-1), torch.ones_like(survival), atol=1e-6), "mass")
        if soft:

            def mix(slot, base=0):
                return sum(
                    p[:, j, None] * (row[slot] - base) for j, row in enumerate(cache)
                )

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
            executed,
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
        and (
            not torch.equal(c, c.roll(1, 0)) or not torch.equal(mask, mask.roll(1, 0))
        ),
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
            and (base.state_width, base.cond_width, base.config.hebbian_dim)
            == (54, 62, 32),
            "house",
        )
        self.base, self.loop, self.mode = base, loop, mode
        self.config = base.config
        self.c, self.mask = c.clone(), mask.clone()
        self.variant, self.fixed, self.prior, self.tau = variant, fixed, prior, tau
        self.session = object()
        self.last = None
        self.commit_hebbian = commit_hebbian
        self.writes = self.total_passes = 0
        self.canonical_positions = self.counterfactual_positions = 0
        self.executed_histogram = [0] * 4
        self.peak_loop_cache_bytes = 0
        self.committed_writes = 0
        self.counterfactual_forwards = 0
        self.executed_passes = 0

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
            self.mode not in ("fit", "fit_hard")
            or (past_key_values is None and not use_cache),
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
            self.total_passes += int(self.last.executed)
            self.executed_passes += int(self.last.executed)
            hist = torch.bincount(self.last.depth.detach().flatten(), minlength=5)[
                1:
            ].tolist()
            self.executed_histogram = [
                a + b for a, b in zip(self.executed_histogram, hist)
            ]
            # Count unique backing storage, without counting K/V aliases twice.
            stores = {
                x.untyped_storage().data_ptr(): x.untyped_storage().nbytes()
                for row in self.last.cache
                for x in row
            }
            self.peak_loop_cache_bytes = max(
                self.peak_loop_cache_bytes, sum(stores.values())
            )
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
        # Canonical mathematical recurrence positions are not durable writes.
        if self.commit_hebbian:
            self.canonical_positions += ids.numel()
        else:
            self.counterfactual_positions += ids.numel()
        if use_cache:
            # The returned hebbian_fast is the one committed write per token.
            self.committed_writes += ids.numel()
        else:
            # Training, swap and other counterfactual branches persist no
            # Hebbian state. Their fast weights die with the forward.
            self.counterfactual_forwards += 1
        self.writes = self.committed_writes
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
