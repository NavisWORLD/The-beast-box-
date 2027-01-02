"""Source-isolated bounded association residual on the existing ContextMemoryRead.
Compiled native feature coordinates address learned hidden-space coefficients,
not token IDs, source text or answer rows. Research only.
"""
from dataclasses import dataclass
import math,re
import torch
import torch.nn.functional as F
from beastbox.zeref_retention_v1 import features,dual
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead

def definition_intent(prompt):
    # A broad request-type gate, not a corpus key or answer lookup.
    return bool(re.search(r'\b(?:defin(?:e|ition)|mean(?:ing)?|term|word|explain|teach|what\s+(?:is|are))\b',prompt,re.I))

@torch.no_grad()
def compile_memory(weight,topic_ids):
    if not 0<len(topic_ids)<=128:raise ValueError('binding capacity')
    pairs=[tuple(ids[:2]) if len(ids)>=2 else (ids[0],ids[0]) for ids in topic_ids]
    if len(set(pairs))!=len(pairs):raise ValueError('topic collision')
    x=features(weight,torch.tensor(pairs))[:,0]
    d,min_sv=dual(x)
    return (d.T@x.double()).float(),d.T.float(),float(min_sv)

@torch.no_grad()
def select_code(weight,ids,P,C,eligible=True):
    zero=torch.zeros(C.shape[1])
    if not eligible:return zero,False,0.
    pairs=sorted(set((i,i) for i in ids if i>=4)|set((a,b) for a,b in zip(ids,ids[1:]) if a>=4 and b>=4))
    if not pairs:return zero,False,0.
    x=features(weight,torch.tensor(pairs))[:,0]
    power=((x@P)*x).sum(-1);valid=power>.5;peak=float(power.max())
    if int(valid.sum())!=1:return zero,False,peak
    coordinates=(x[valid]@C)[0]
    index=int(coordinates.abs().argmax())
    # Require a dominant native dual coordinate; no lookup of words.
    if not bool(torch.isfinite(coordinates).all()) or float(coordinates[index])<.9 or float((coordinates-torch.eye(len(zero))[index]).abs().max())>.35:return zero,False,peak
    zero[index]=1
    return zero,True,peak

def residual(h,weights,code,active,alpha=1.):
    # Each coordinate has its own bounded hidden map and bias. No shared
    # trainable coefficient can overwrite a different source's association.
    u=F.normalize(h,dim=-1);c=code.to(u)
    ids=c.argmax(dim=-1)
    W,b=weights
    raw=(torch.bmm(u.unsqueeze(1),W[ids]).squeeze(1)+b[ids])*h.norm(dim=-1,keepdim=True)*alpha*active[...,None].to(u)
    cap=.5*h.norm(dim=-1,keepdim=True)
    return raw*(cap/raw.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)

@dataclass(frozen=True)
class IsolatedAssociationRead(ContextMemoryRead):
    weights: tuple=()
    code: torch.Tensor|None=None
    active: bool=False
    alpha: float=1.
    def apply(self,hidden):
        if self.scope!='owner' or self.source_label!='TAUGHT' or len(self.support_sha256)!=64 or any(c not in '0123456789abcdef' for c in self.support_sha256):raise ValueError('isolated association scope refused')
        if hidden.ndim!=3 or not math.isfinite(self.alpha) or not 0<=self.alpha<=1:raise ValueError('invalid hidden/gain')
        h=hidden[:,-1];d=h.shape[-1]
        if self.code is None or self.code.ndim!=1 or not 0<len(self.code)<=128 or not bool(torch.isfinite(self.code).all()):raise ValueError('invalid source coordinate')
        n=len(self.code)
        if len(self.weights)!=2 or self.weights[0].shape!=(n,d,d) or self.weights[1].shape!=(n,d) or any(not bool(torch.isfinite(w).all()) for w in self.weights):raise ValueError('invalid compiled association')
        if self.alpha==0 or not self.active:return hidden
        if not bool(((self.code==0)|(self.code==1)).all()) or int(self.code.sum())!=1:raise ValueError('invalid active coordinate')
        r=residual(h,tuple(w.to(h) for w in self.weights),self.code.expand(len(h),-1),torch.full((len(h),),True),self.alpha)
        return ContextMemoryRead(r,self.scope,self.source_label,self.support_sha256,.5).apply(hidden)
