"""CST C129 native projection memory. Shadow only. No serving or persistence side effects."""

import math

import torch
from torch.nn import functional as F

from beastbox.zeref_synaptic_consolidation import PhaseMemoryRead, SynapticPolicy

FAST = SynapticPolicy().rho
SLOW = 0.9995
ETA = 1 - FAST
FLUSH = round(1 / ETA)
HORIZON = 5120 + 96 + FLUSH
ALPHA = 4 / (SLOW**HORIZON)
WIDTH = 1024


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def shutter(novel, error, magnitude, load, entropy, energy):
    """A scalar per authorized trace. Equal bounded contributions, confidence floor."""
    args = torch.stack(
        torch.broadcast_tensors(novel, error, magnitude, load, entropy, energy)
    )
    require(
        torch.isfinite(args).all() and (args >= 0).all() and (args <= 1).all(),
        "gate range",
    )
    evidence = (novel + error + magnitude + entropy + energy) / 5
    return (1 - load) * (1 + evidence) / 2


class Trace:
    """Rank-one coordinates. Matrix factors are fixed for each authorized binding."""

    def __init__(self, count):
        self.e = torch.zeros(count, dtype=torch.double)
        self.s = self.e.clone()
        self.f = self.e.clone()
        self.tick = 0

    def advance(self, impulse, gate):
        require(
            impulse.shape == self.e.shape == gate.shape
            and (impulse.abs() <= 1).all()
            and (gate >= 0).all()
            and (gate <= 1).all(),
            "trace domain",
        )
        self.f = FAST * self.f + ETA * self.e
        self.s = SLOW * self.s + ALPHA * gate * self.e
        self.e = FAST * self.e + impulse
        self.tick += 1


def features(weight, ids):
    # Fixed native adjacent-token map. No document frequencies, parser or label index.
    d = weight.size(1)
    gen = torch.Generator().manual_seed(WIDTH)
    proj = torch.randn((2, d, WIDTH), generator=gen)
    x = F.normalize(weight[ids] - weight.mean(0), dim=-1)
    return F.normalize(
        torch.cos(
            math.sqrt(d) * ((x[..., :-1, :] @ proj[0]) + (x[..., 1:, :] @ proj[1]))
        ),
        dim=-1,
    )


def dual(x):
    x = x.double()
    least = float(torch.linalg.svdvals(x)[-1])
    require(len(x) <= x.size(1) and least > 0.5, "conditioning or capacity")
    return torch.linalg.solve(x @ x.T, x), least


def encode_post(model, states, targets):
    # Maximize desired tied score along the tangent plane at native support state.
    keys = F.normalize(states, dim=-1)
    direction = model.token.weight[targets] * model.norm.weight
    tangent = F.normalize(
        direction - (direction * keys).sum(-1, keepdim=True) * keys, dim=-1
    )
    values = -0.5 * keys + math.sqrt(0.75) * tangent
    return torch.cat([keys, values], 1).flatten(1) / 2


class Native:
    """Only two dense matrices survive consolidation. No support keys or text at read time."""

    def __init__(self, projector, synapses, sha):
        self.projector = projector.float()
        self.synapses = synapses.float()
        self.sha = sha

    @classmethod
    def form(cls, x, post, strength, sha):
        d, _ = dual(x)
        return cls(d.T @ x.double(), d.T @ (post.double() * strength[:, None]), sha)

    def forward(self, weight, ids, *, scope):
        require(scope == "owner", "owner only")
        x = features(weight, ids)
        return self.read(x, scope=scope)

    def read(self, x, *, scope):
        require(scope == "owner", "owner only")
        require(
            x.ndim == 3 and x.shape[1] > 0 and torch.isfinite(x).all(),
            "missing or invalid span",
        )
        # Projected energy is the fraction explained by the taught subspace.
        power = ((x @ self.projector) * x).sum(-1)
        valid = power > 0.5
        accepted = valid.sum(-1) == 1
        pooled = (x * valid[..., None]).sum(1)
        fields = (pooled @ self.synapses).reshape(len(x), 4, -1)
        strength = fields.norm(dim=-1).mean(1, keepdim=True) * 2
        keys, values = F.normalize(fields, dim=-1).chunk(2, 1)
        return keys, values, accepted[:, None] * strength.clamp(max=1), power.amax(1)


def phase(keys, values, gain, sha):
    """Per-call read. Uses the native post-Hebbian phase operator on every decode."""
    return NativePhase(keys, values, gain, "owner", "TAUGHT", sha)


class NativePhase(PhaseMemoryRead):
    def apply(self, hidden):
        # Calibrated relative cap of existing typed phase operator.
        scale = 0.5 * hidden[:, -1].norm(dim=-1)[:, None, None]
        return PhaseMemoryRead(
            self.keys,
            self.values * scale,
            self.relevance_gate,
            self.scope,
            self.source_label,
            self.support_sha256,
        ).apply(hidden)


def contrast_post(model, states, targets):
    """v2. Solve the support-only worst-competitor read with a dual simplex iterate."""
    keys = F.normalize(states, dim=-1)
    weight = model.token.weight * model.norm.weight
    h = keys.flatten(0, 1)
    y = targets.flatten()
    target = weight[y]
    # Initialize at the uniform competing distribution, excluding the target.
    avg = (weight.sum(0) - target) / (len(weight) - 1)
    best = torch.full_like(h[:, 0], -torch.inf)
    upper = -best
    keep = torch.zeros_like(h)
    for t in range(math.isqrt(weight.size(0))):
        direction = target - avg
        unit = F.normalize(direction, dim=-1)
        shifted = h + 0.5 * unit
        z = shifted @ weight.T
        z.scatter_(1, y[:, None], -torch.inf)
        rival = z.argmax(-1)
        margin = ((target - weight[rival]) * shifted).sum(-1)
        keep = torch.where((margin > best)[:, None], unit, keep)
        best = torch.maximum(margin, best)
        upper = torch.minimum(upper, (direction * shifted).sum(-1))
        avg = avg.lerp(weight[rival], 2 / (t + 2))
    return torch.cat([keys, keep.reshape_as(keys)], 1).flatten(1) / 2, best, upper
