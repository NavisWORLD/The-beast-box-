"""Cory Davis's released HF shared block, imported into the native 46-layer house.

Source: phera-ra/zeref-loop-chat@3347ba877d70f90deb4921e9f8858462ba6eb79f.
The shared block retains its original 414 FFN width; the widened native base
retains 1531. Both have hidden width 256, HER54 and cond62. The full-prefix
shadow route does not register or alter a base parameter, and refuses cached
incremental serving: a separate export/cache parity proof is still required.
"""
from __future__ import annotations
import hashlib,io,math
from pathlib import Path
import torch
from torch import nn
try:
    from models.rawrphos.architecture.model import Block, RMSNorm, RawrphosConfig, Trinity
except ModuleNotFoundError:
    from rawrphos.architecture.model import Block, RMSNorm, RawrphosConfig, Trinity

HF_REVISION="3347ba877d70f90deb4921e9f8858462ba6eb79f"
HF_SHA256="09736aaa6daeb5f4d775dc888f6ace70b356935860ac08a473da3dfbeb76cd35"
HF_BYTES=2498450
PARTS=(
 ("loop_weights.part00",700000,"f168bf3041dc32a64d524f9b5b5a6f7f6d428220ed3a9a530f50f89b82069980"),
 ("loop_weights.part01",700000,"d580112fcd026f84f1b5defda77577c3c04b5bdae37ad0934285ae15db71dbbc"),
 ("loop_weights.part02",700000,"624e320606b6348bc3229fb8e2d3e87456cd325785f7022ca355f16aa1f03215"),
 ("loop_weights.part03",398450,"2e340c21241d559ffb64693fb733386f7154afa72ed1e3ed2247eb8fda5c555f"),
)
def sha(b):return hashlib.sha256(b).hexdigest()
def load_hf_sidecar(directory):
    """No network or unsafe pickle on the native runtime path."""
    pieces=[]
    for name,n,digest in PARTS:
        with (Path(directory)/name).open("rb") as f:b=f.read(n+1)
        if len(b)!=n or sha(b)!=digest:raise ValueError("HF loop chunk mismatch: "+name)
        pieces.append(b)
    raw=b"".join(pieces)
    if len(raw)!=HF_BYTES or sha(raw)!=HF_SHA256:raise ValueError("HF loop sidecar digest mismatch")
    state=torch.load(io.BytesIO(raw),map_location="cpu",weights_only=True)
    if not isinstance(state,dict) or any(not torch.is_tensor(v) or not torch.isfinite(v).all() for v in state.values()):
        raise ValueError("invalid HF sidecar tensor data")
    return state

class HaltUnit(nn.Module):
    def __init__(self):
        super().__init__();self.norm=RMSNorm(256);self.proj=nn.Linear(373,1)
    def forward(self,h,s,om,c):
        return torch.sigmoid(self.proj(torch.cat([self.norm(h),s,om[...,None],c[:,None,:].expand(-1,h.shape[1],-1)],dim=-1)).squeeze(-1))

def ponder_probs(l):
    survive=torch.ones_like(l[...,0]);p=[]
    for k in range(l.shape[-1]-1):
        p.append(l[...,k]*survive);survive=survive*(1-l[...,k])
    p.append(survive)
    return torch.stack(p,-1)

class HuggingFaceLoop46(nn.Module):
    def __init__(self,base,sidecar):
        super().__init__()
        c=base.config
        if (c.n_layers,c.d_model,c.n_heads,base.state_width,base.cond_width,c.hebbian_dim)!=(46,256,4,54,62,32) or not c.hebbian:
            raise ValueError("HF loop expects native 46/256/4/54/62/32 house")
        # A compact shared block is itself independent of the base FFN width.
        cfg=RawrphosConfig.from_dict(dict(c.to_dict(),ffn_hidden=414))
        self.loop=Block(cfg,final=False)
        self.input_link=nn.Linear(256,256,bias=False)
        self.pass_embed=nn.Parameter(torch.zeros(4,256))
        self.loop_out=nn.Linear(256,256,bias=False)
        self.halt=HaltUnit()
        expected=self.state_dict()
        if set(sidecar)!=set(expected) or any(sidecar[k].shape!=v.shape or sidecar[k].dtype!=v.dtype or not torch.isfinite(sidecar[k]).all() for k,v in expected.items()):
            raise ValueError("HF sidecar shape/dtype/key mismatch")
        self.load_state_dict(sidecar,strict=True)
    def run(self,h0,s0,cond,mode="hard",fixed_passes=None,tau=0.9):
        if mode not in ("none","fixed","hard","soft"):raise ValueError("bad loop mode")
        if h0.ndim!=3 or h0.shape[-1]!=256 or s0.shape!=(*h0.shape[:2],54) or cond.shape!=(h0.shape[0],62) or not torch.isfinite(cond).all() or (cond.abs()>1).any():
            raise ValueError("HF loop conditioning shape/range")
        if mode=="none":return h0,{"mode":mode,"executed_passes":0,"s_out":s0,"probs":None,"k_used":None,"omega_out":None}
        kmax=4 if fixed_passes is None else fixed_passes
        if type(kmax) is not int or not 1<=kmax<=4 or not math.isfinite(tau) or not 0<tau<=1:raise ValueError("loop pass/threshold")
        b,t,_=h0.shape;mask=torch.ones(b,t,dtype=torch.bool,device=h0.device)
        hp,sp=h0,s0;hs=[];ss=[];oms=[];lams=[]
        active=torch.ones(b,t,dtype=torch.bool,device=h0.device)
        survive=h0.new_ones(b,t);cum=h0.new_zeros(b,t)
        used=torch.full((b,t),kmax,dtype=torch.long,device=h0.device)
        for k in range(kmax):
            x=hp+self.input_link(h0)+self.pass_embed[k];h=self.loop.n1(x)
            y,om,_,_=self.loop.attn(h,sp,mask,None,False)
            x=x+y
            s=self.loop.transition(sp,h,om) if isinstance(self.loop.transition,Trinity) else self.loop.transition(sp,om)
            x=x+self.loop.ffn(self.loop.n2(x))
            if mode=="hard":
                x=torch.where(active[...,None],x,hp);s=torch.where(active[...,None],s,sp)
                om=torch.where(active,om,oms[-1] if oms else om)
            hs.append(x);ss.append(s);oms.append(om)
            lam=self.halt(x,s,om,cond);lams.append(lam)
            if mode=="hard":
                p=lam*survive if k<kmax-1 else survive
                if k<kmax-1:survive=survive*(1-lam)
                cum=cum+p
                hit=active & (cum>=tau)
                used=torch.where(hit,torch.full_like(used,k+1),used)
                active=active & ~hit
            hp,sp=x,s
            if mode=="hard" and not bool(active.any()) and k<kmax-1:break
        executed=len(hs)
        for _ in range(kmax-executed):
            hs.append(hs[-1]);ss.append(ss[-1]);oms.append(oms[-1]);lams.append(lams[-1])
        h=torch.stack(hs,2);s=torch.stack(ss,2);om=torch.stack(oms,2)
        p=ponder_probs(torch.stack(lams,2)) if executed==kmax else None
        if mode=="soft":
            out=h0+self.loop_out((p[...,None]*(h-h0[:,:,None,:])).sum(2))
            sout=(p[...,None]*s).sum(2);oout=(p*om).sum(2);used=None
        elif mode=="fixed":
            out=h0+self.loop_out(h[:,:,-1]-h0);sout=s[:,:,-1];oout=om[:,:,-1]
        else:
            i=(used-1)
            selected=h.gather(2,i[...,None,None].expand(-1,-1,1,256)).squeeze(2)
            out=h0+self.loop_out(selected-h0)
            sout=s.gather(2,i[...,None,None].expand(-1,-1,1,54)).squeeze(2);oout=om.gather(2,i[...,None]).squeeze(2)
        return out,{"mode":mode,"executed_passes":executed,"s_out":sout,"omega_out":oout,"probs":p,"k_used":used}
    def native_forward(self,base,ids,*,condition62=None,mode="hard",fixed_passes=None,tau=0.9,targets=None):
        """Use the actual native pre-Hebbian hook. No cache reuse or commit."""
        cond=condition62
        if cond is None:cond=torch.zeros(ids.shape[0],62,device=ids.device,dtype=base.token.weight.dtype)
        if cond.shape!=(ids.shape[0],62) or not torch.isfinite(cond).all() or (cond.abs()>1).any():raise ValueError("cond62 invalid")
        def hook(h,s):
            out,r=self.run(h,s,cond.to(h),mode,fixed_passes,tau)
            receipt={"schema":"zeref-hf-loop46-shadow/v1","production_routed":False,"source_revision":HF_REVISION,"source_sha256":HF_SHA256,"condition_present":condition62 is not None,"executed_passes":r["executed_passes"],"mode":mode,"loop_ffn_width":414,"durable_writes":0}
            if r["k_used"] is not None:receipt["mean_k"]=float(r["k_used"].float().mean().detach())
            if r["probs"] is not None:receipt["expected_k"]=float((r["probs"]*torch.arange(1,r["probs"].shape[-1]+1,device=h.device)).sum(-1).mean().detach())
            return out,receipt
        return base(ids,targets=targets,condition54=condition62,loop46=hook,use_cache=False)
