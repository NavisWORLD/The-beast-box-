"""Selective gate extension of the existing owner-scoped ContextMemoryRead.
Use the existing CST native adjacent-token feature/dual projection geometry.
Only bounded dense matrices persist, no token identities or answer table.
"""
from dataclasses import dataclass
import math
import torch
import torch.nn.functional as F
from beastbox.zeref_retention_v1 import features, dual
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead

@torch.no_grad()
def compile_memory(weight, topic_ids):
    if not 0<len(topic_ids)<=128:raise ValueError('binding capacity')
    pairs=[tuple(ids[:2]) if len(ids)>=2 else (ids[0],ids[0]) for ids in topic_ids]
    if len(set(pairs))!=len(pairs):raise ValueError('topic feature collision')
    x=features(weight,torch.tensor(pairs))[:,0]
    d,min_sv=dual(x)
    gen=torch.Generator().manual_seed(1402027)
    codes=F.normalize(x@torch.randn(x.shape[1],weight.shape[1],generator=gen),dim=-1)
    P=(d.T@x.double()).float();C=(d.T@codes.double()).float()
    return P,C,float(min_sv)

@torch.no_grad()
def select_code(weight,ids,P,C):
    # The current submitted prompt's token pairs are ephemeral. Include
    # self-pairs for one-token concepts, adjacent pairs for multi-token.
    pairs=sorted(set((i,i) for i in ids if i>=4)|set((a,b) for a,b in zip(ids,ids[1:]) if a>=4 and b>=4))
    if not pairs:return torch.zeros(weight.shape[1]),False,0.
    x=features(weight,torch.tensor(pairs))[:,0]
    power=((x@P)*x).sum(-1)
    valid=power>.5
    peak=float(power.max())
    if int(valid.sum())!=1:return torch.zeros(weight.shape[1]),False,peak
    return F.normalize(x[valid]@C,dim=-1)[0],True,peak

def residual(h,weights,code,active,alpha=1.):
    u=F.normalize(h,dim=-1);c=code.to(u)
    raw=(u@weights[0]+c@weights[1]+(u*c)@weights[2])*h.norm(dim=-1,keepdim=True)*alpha*active[...,None].to(u)
    cap=.5*h.norm(dim=-1,keepdim=True)
    return raw*(cap/raw.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)

@dataclass(frozen=True)
class SelectiveAssociationRead(ContextMemoryRead):
    weights: tuple = ()
    code: torch.Tensor | None = None
    active: bool = False
    alpha: float = 1.
    def apply(self,hidden):
        if self.scope!='owner' or self.source_label!='TAUGHT' or len(self.support_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.support_sha256):
            raise ValueError('selective association scope refused')
        if hidden.ndim!=3 or not math.isfinite(self.alpha) or not 0<=self.alpha<=1:raise ValueError('invalid hidden/gain')
        h=hidden[:,-1];d=h.shape[-1]
        if len(self.weights)!=3 or any(w.shape!=(d,d) or not bool(torch.isfinite(w).all()) for w in self.weights) or self.code is None or self.code.shape!=(d,) or not bool(torch.isfinite(self.code).all()):raise ValueError('invalid compiled association')
        if self.alpha==0 or not self.active:return hidden
        r=residual(h,tuple(w.to(h) for w in self.weights),self.code,torch.full((len(h),),True),self.alpha)
        return ContextMemoryRead(r,self.scope,self.source_label,self.support_sha256,.5).apply(hidden)
