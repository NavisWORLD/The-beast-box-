"""Opt-in native 32x32 synaptic correction, research only.

Cory Shane Davis, Cosmic Synapse Theory. No new checkpoint schema, no implicit
writes. Callers own the fast/slow state and explicitly supply trusted utility.
"""
from dataclasses import dataclass
import math
import torch
import torch.nn.functional as F

@dataclass(frozen=True)
class SynapticPolicy:
    rho: float = .9
    eta: float = .1
    alpha: float = .25
    anchor: float = .02
    eta_slow: float = .005
    fast_cap: float = 1.
    slow_cap: float = 1.

    def __post_init__(self):
        if not (0 <= self.rho < 1 and 0 < self.eta <= 1 and 0 <= self.alpha <= 1
                and 0 <= self.anchor <= 1-self.rho and 0 < self.eta_slow < self.eta
                and 0 < self.fast_cap <= 1 and 0 < self.slow_cap <= 1):
            raise ValueError('unstable synaptic policy')


def unit(x):
    return x / x.norm(dim=-1, keepdim=True).clamp_min(1.)


def cap(x, bound=1.):
    return x / (x.flatten(-2).norm(dim=-1, keepdim=True) / bound).clamp_min(1.)[...,None]


def step(fast, slow, pre, post, modulation, utility, policy=SynapticPolicy(), *, commit=True):
    """Causal read precedes this update; no write when commit=False.

    pre/post are actual projected native activities, not raw sensor labels.
    Gate utility must come from supervised or independently measured benefit,
    never model frequency. Unit-vector Oja term is per postsynaptic row.
    """
    if fast.shape != slow.shape or fast.ndim != 3 or pre.shape != post.shape or pre.shape != fast.shape[:2] or fast.shape[-1] != pre.shape[-1]:
        raise ValueError('synaptic shape mismatch')
    if any(not bool(torch.isfinite(x).all()) for x in (fast,slow,pre,post)):
        raise ValueError('invalid synaptic values')
    if not all(math.isfinite(float(g)) and 0 <= float(g) <= 1 for g in (modulation,utility)):
        raise ValueError('invalid modulation/utility')
    if not commit:
        return fast, slow
    x,y=unit(pre),unit(post)
    outer=y.unsqueeze(-1)*x.unsqueeze(-2)
    oja=y.square().unsqueeze(-1)*fast
    candidate=policy.rho*fast + policy.eta*modulation*(outer-policy.alpha*oja)-policy.anchor*(fast-slow)
    next_fast=cap(candidate,policy.fast_cap)
    # Bounded convex combination, no permanent write for unvalidated output.
    next_slow=cap(slow+policy.eta_slow*utility*(next_fast-slow),policy.slow_cap)
    return next_fast,next_slow


def retrieve(q, keys, values, *, temperature=.2, relevance=None, compatibility=None, beta=.25, gamma=.25):
    """Bounded latent retrieval, no text or answer interpolation in the decoder.

    The memory values must be independently acquired from support, and only
    from the same authorized scope. An empty/zero control has exact zero.
    """
    if q.ndim != 2 or keys.ndim!=2 or values.shape!=keys.shape or q.shape[-1]!=keys.shape[-1] or not .05<=temperature<=1 or not 0<=beta<=1 or not 0<=gamma<=1:
        raise ValueError('invalid retrieval contract')
    if any(not bool(torch.isfinite(x).all()) for x in (q,keys,values)):
        raise ValueError('invalid memory values')
    if not len(keys): return torch.zeros_like(q), q.new_zeros((len(q),0))
    score=F.normalize(q,dim=-1) @ F.normalize(keys,dim=-1).T / temperature
    for data,weight in ((relevance,beta),(compatibility,gamma)):
        if data is not None:
            if data.shape != score.shape or not bool(torch.isfinite(data).all()) or bool((data.abs()>1).any()): raise ValueError('invalid relevance')
            score=score+weight*data
    a=score.softmax(-1)
    return a @ unit(values), a


def importance_penalty(parameter, reference, importance, strength):
    if parameter.shape!=reference.shape or parameter.shape!=importance.shape or not math.isfinite(strength) or strength<0 or not bool(torch.isfinite(importance).all()) or bool((importance<0).any()):
        raise ValueError('invalid importance')
    return .5*strength*(importance*(parameter-reference).square()).sum()

@dataclass(frozen=True)
class ContextMemoryRead:
    """Explicit local diagnostic read. Only authorised support-derived state.

    This is not a normal serving input, does not mutate weights/fast memory,
    and is never populated from guest turns or an untrusted browser packet.
    """
    residual: torch.Tensor
    scope: str
    source_label: str
    support_sha256: str
    max_relative_norm: float = .5

    def apply(self, hidden):
        if self.scope!='owner' or self.source_label!='TAUGHT' or len(self.support_sha256)!=64 or any(x not in '0123456789abcdef' for x in self.support_sha256):
            raise ValueError('context memory provenance/scope refused')
        if hidden.ndim!=3 or self.residual.shape!=(hidden.shape[0],hidden.shape[-1]) or not 0<self.max_relative_norm<=.5 or not bool(torch.isfinite(self.residual).all()):
            raise ValueError('context memory shape or bound')
        last=hidden[:,-1,:];r=self.residual.to(last);radius=last.norm(dim=-1,keepdim=True)*self.max_relative_norm
        r=r*(radius/r.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)
        return torch.cat((hidden[:,:-1,:],(last+r)[:,None,:]),dim=1)

@dataclass(frozen=True)
class PhaseMemoryRead:
    """Two learned support-state values, selected by actual native hidden state.

    The caller supplies explicitly taught and relevance-screened state keys and
    values; no target token IDs, step index or forced stop enters this operation.
    Normal guest/browser paths never construct this owner-only research input.
    """
    keys: torch.Tensor
    values: torch.Tensor
    relevance_gate: torch.Tensor
    scope: str
    source_label: str
    support_sha256: str
    temperature: float = .05

    def apply(self, hidden):
        if hidden.ndim!=3 or self.keys.shape!=self.values.shape or self.keys.ndim!=3 or self.keys.shape!=(hidden.shape[0],2,hidden.shape[-1]) or self.relevance_gate.shape!=(hidden.shape[0],1):
            raise ValueError('phase memory shape mismatch')
        if not .05<=self.temperature<=1 or any(not bool(torch.isfinite(x).all()) for x in (self.keys,self.values,self.relevance_gate)) or bool(((self.relevance_gate<0)|(self.relevance_gate>1)).any()):
            raise ValueError('phase memory invalid gate or value')
        last=hidden[:,-1];k=self.keys.to(last);v=self.values.to(last);gate=self.relevance_gate.to(last)
        s=torch.bmm(F.normalize(k,dim=-1),F.normalize(last,dim=-1).unsqueeze(-1)).squeeze(-1)
        a=(s/self.temperature).softmax(-1);r=gate*torch.bmm(a.unsqueeze(1),v).squeeze(1)
        return ContextMemoryRead(r,self.scope,self.source_label,self.support_sha256).apply(hidden)
