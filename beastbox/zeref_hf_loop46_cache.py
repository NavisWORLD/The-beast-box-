"""Causal cached controller for the published compact shared HF loop.

Shadow only. Every token is evaluated by the same native layer boundary once.
For hard mode a halted token carries its prior pass K/V/state into every later
pass, *before* any later token can attend to that position. This differs from
legacy parallel hard prefill, which replaced cached K/V only after attention.
"""
from __future__ import annotations
from dataclasses import dataclass
import math
import torch
try:
    from beastbox.zeref_hf_loop46 import HF_REVISION, HF_SHA256, ponder_probs
except ModuleNotFoundError:
    from zeref_hf_loop46 import HF_REVISION, HF_SHA256, ponder_probs

@dataclass(frozen=True)
class PassCache:
    key: torch.Tensor
    value: torch.Tensor
    state: torch.Tensor

@dataclass(frozen=True)
class NativeCache:
    boundary: object
    scope: object
    positions: int
    base: object
    passes: tuple[PassCache,...]
    condition: torch.Tensor | None

def empty_pass(h):
    b=h.shape[0]
    return PassCache(h.new_empty((b,4,0,64)),h.new_empty((b,4,0,64)),h.new_empty((b,0,54)))

def append_carried(prior,carry):
    # Carry only the CURRENT token from the previous pass. Never overwrite
    # or reuse the previous pass's older positions at a different depth.
    return PassCache(torch.cat((prior.key,carry.key[:,:,-1:]),2),
                     torch.cat((prior.value,carry.value[:,:,-1:]),2),
                     torch.cat((prior.state,carry.state[:,-1:]),1))

def torch_pass(side,h0,hprev,state,cond,k,prior):
    """Same tensors/math as the separate ONNX shared-pass graph."""
    b=h0.shape[0]; mask=torch.ones(b,prior.key.shape[2]+1,dtype=torch.bool,device=h0.device)
    blk=side.loop;x=hprev+side.input_link(h0)+side.pass_embed[k]
    h=blk.n1(x)
    y,om,c,_=blk.attn(h,state,mask,{"key":prior.key,"value":prior.value,"state":prior.state},False)
    x=x+y;ns=blk.transition(state,h,om);x=x+blk.ffn(blk.n2(x));lam=side.halt(x,ns,om,cond)
    return x,ns,om,lam,side.loop_out(x-h0),PassCache(c["key"],c["value"],c["state"])

class HFCausalLoop:
    """A per-session, explicit shadow controller. No shared or durable state.

    The native base cache and per-pass caches travel together. Changing the
    condition or mode requires a new session. Pass cache tensors are never
    modified in-place. A caller can discard an entire speculative return.
    """
    def __init__(self,base,side,*,mode="hard",fixed_passes=None,tau=.9,executor=None):
        if mode not in ("none","fixed","hard","soft"):raise ValueError("mode")
        if fixed_passes is not None and (type(fixed_passes) is not int or not 1<=fixed_passes<=4):raise ValueError("passes")
        if not math.isfinite(tau) or not 0<tau<=1:raise ValueError("tau")
        if base.training or side.training:raise ValueError("inference shadow requires eval()")
        self.base=base;self.side=side;self.mode=mode
        self.kmax=0 if mode=="none" else (4 if fixed_passes is None else fixed_passes)
        self.tau=tau;self.executor=executor or torch_pass
        self.boundary=object()

    def _token(self,h0,s0,cond,prior):
        if self.mode=="none":return h0,(),0,torch.zeros(h0.shape[:2],device=h0.device,dtype=torch.long)
        b=h0.shape[0]
        if not prior:prior=tuple(empty_pass(h0) for _ in range(self.kmax))
        if len(prior)!=self.kmax:raise ValueError("pass count mismatch")
        hp,sp=h0,s0;active=torch.ones((b,1),device=h0.device,dtype=torch.bool)
        survive=h0.new_ones((b,1));cum=h0.new_zeros((b,1))
        lams=[];deltas=[];caches=[];executed=0
        last_delta=torch.zeros_like(h0)
        used=torch.full((b,1),self.kmax,device=h0.device,dtype=torch.long)
        for k in range(self.kmax):
            old=prior[k]
            if self.mode=="hard" and not bool(active.any()):
                # All rows halted. Future pass entries are still appended
                # so the next token sees complete same-pass history.
                caches.append(append_carried(old,caches[-1]));continue
            x,s,om,lam,delta,c=self.executor(self.side,h0,hp,sp,cond,k,old)
            executed+=1
            if self.mode=="hard":
                if k:
                    carried=append_carried(old,caches[-1])
                    # Rows inactive at entry carry state and K/V exactly.
                    mask=active[:,None,:,None]
                    c=PassCache(torch.cat((old.key,torch.where(mask,c.key[:,:,-1:],carried.key[:,:,-1:])),2),
                                torch.cat((old.value,torch.where(mask,c.value[:,:,-1:],carried.value[:,:,-1:])),2),
                                torch.cat((old.state,torch.where(active[...,None],c.state[:,-1:],carried.state[:,-1:])),1))
                    x=torch.where(active[...,None],x,hp);s=torch.where(active[...,None],s,sp)
                    delta=torch.where(active[...,None],delta,last_delta)
                p=lam*survive if k<self.kmax-1 else survive
                if k<self.kmax-1:survive=survive*(1-lam)
                cum=cum+p
                hit=active & ((cum>=self.tau) | (k==self.kmax-1))
                used=torch.where(hit,torch.full_like(used,k+1),used)
                active=active & ~hit
            hp,sp=x,s;last_delta=delta;deltas.append(delta);lams.append(lam);caches.append(c)
        if self.mode=="soft":
            p=ponder_probs(torch.stack(lams,2))
            delta=(p[...,None]*torch.stack(deltas,2)).sum(2)
            y=h0+delta
        else:
            # Per-row hard h already freezes at its selected pass; fixed
            # h is the final pass. No computation to manufacture later K.
            y=h0+last_delta
        return y,tuple(caches),executed,used

    def advance(self,ids,*,scope,cache=None,condition62=None):
        if self.base.training or self.side.training:raise ValueError("eval only")
        if not isinstance(ids,torch.Tensor) or ids.dtype!=torch.long or ids.ndim!=2 or ids.shape[1]<1:raise ValueError("ids")
        if scope is None:raise ValueError("explicit isolated scope required")
        b,t=ids.shape
        cond=condition62
        if cond is not None and (cond.shape!=(b,62) or not torch.isfinite(cond).all() or (cond.abs()>1).any()):raise ValueError("condition62")
        prev=None;prior=();pos=0
        if cache is not None:
            if not isinstance(cache,NativeCache) or cache.boundary is not self.boundary or cache.scope is not scope:raise ValueError("cache scope/boundary mismatch")
            if (cache.condition is None)!=(cond is None) or (cond is not None and not torch.equal(cache.condition,cond)):raise ValueError("condition changed; refold context")
            pos=cache.positions;prev=cache.base;prior=cache.passes
            if len(prior)!=self.kmax or any(p.key.shape!=(b,4,pos,64) or p.value.shape!=(b,4,pos,64) or p.state.shape!=(b,pos,54) for p in prior):raise ValueError("pass cache shape")
        c_hold=None if cond is None else cond.detach().clone()
        if cond is None:cond=torch.zeros(b,62,dtype=self.base.token.weight.dtype,device=ids.device)
        depths=[];calls=[];returned=prior
        def hook(h,s):
            nonlocal returned
            ys=[]
            for j in range(h.shape[1]):
                y,returned,ex,k=self._token(h[:,j:j+1],s[:,j:j+1],cond.to(h),returned)
                ys.append(y);calls.append(ex);depths.append(k.detach())
            return torch.cat(ys,1),{"schema":"zeref-hf-causal-loop46-shadow/v1","label":"DERIVED","source_revision":HF_REVISION,"source_sha256":HF_SHA256,"mode":self.mode,"production_routed":False,"durable_writes":0,"evaluated_positions":t,"executed_passes":calls.copy(),"selected_passes":torch.cat(depths,1).cpu().tolist()}
        # There is only one native forward per admitted chunk. It computes
        # exactly one fast-state activation update for each admitted token.
        with torch.inference_mode():
            result=self.base(ids,condition54=condition62,past_key_values=prev,loop46=hook,use_cache=True)
        return result,NativeCache(self.boundary,scope,pos+t,result["past_key_values"],returned,c_hold)
