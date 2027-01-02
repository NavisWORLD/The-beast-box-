"""CST folded association residual: explicit owner-only native post-Hebbian read.
No base-parameter, default serving, retrieval, or fast-state mutation.
"""
from dataclasses import dataclass
import math
import torch
import torch.nn.functional as F
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead

def components(h, matrix, gate_vector, gate_bias, alpha=1., hard=True):
    u=F.normalize(h,dim=-1)
    prob=torch.sigmoid(u@gate_vector+gate_bias)
    gate=prob*(prob>=.5).to(prob) if hard else prob
    raw=(u@matrix)*h.norm(dim=-1,keepdim=True)*gate[...,None]*alpha
    cap=.5*h.norm(dim=-1,keepdim=True)
    residual=raw*(cap/raw.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)
    return residual,prob

@dataclass(frozen=True)
class FoldedAssociationRead(ContextMemoryRead):
    matrix: torch.Tensor | None = None
    gate_vector: torch.Tensor | None = None
    gate_bias: torch.Tensor | None = None
    alpha: float = 1.
    def apply(self,hidden):
        if self.scope!='owner' or self.source_label!='TAUGHT' or len(self.support_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.support_sha256):
            raise ValueError('folded association provenance/scope refused')
        if hidden.ndim!=3 or hidden.shape[0]<1 or hidden.shape[1]<1 or not math.isfinite(self.alpha) or not 0<=self.alpha<=1:
            raise ValueError('folded association shape or gain')
        h=hidden[:,-1];d=h.shape[-1]
        params=[self.matrix,self.gate_vector,self.gate_bias]
        if any(x is None or not bool(torch.isfinite(x).all()) for x in params) or self.matrix.shape!=(d,d) or self.gate_vector.shape!=(d,) or self.gate_bias.shape!=():
            raise ValueError('folded association invalid weights')
        if self.alpha==0:return hidden
        r,_=components(h,self.matrix.to(h),self.gate_vector.to(h),self.gate_bias.to(h),self.alpha,True)
        return ContextMemoryRead(r,self.scope,self.source_label,self.support_sha256,.5).apply(hidden)
