"""Native PHOS-derived causal language model; no imported checkpoint parameters.

Architecture provenance: QC67 b414724, cosmos_state_ladder.py, PHOS/dyn12.
Differences: tied embeddings, explicit configuration, stable masked softmax,
prefix-correct KV/state caching, safe controls, no automatic weight adaptation.
"""
from dataclasses import asdict, dataclass
import hashlib
import json
import math

import torch
from torch import nn
from torch.nn import functional as F


@dataclass
class RawrphosConfig:
    vocab_size: int = 4096
    d_model: int = 192
    n_heads: int = 4
    n_layers: int = 4
    max_seq_len: int = 2048
    state_dim: int = 12
    attention_mode: str = 'dyn12'
    gate_init: float = 0.1
    sigma_init: float = 0.2
    state_dt: float = 0.1
    dropout: float = 0.0
    # 2026-10-22 additive: optional in-context Hebbian fast weights (off = exact old model).
    hebbian: bool = False
    hebbian_dim: int = 32
    hebbian_decay: float = 0.9
    hebbian_rate: float = 0.1
    # 2026-10-22 additive: original-kit state ladder rung (phera-ra/QC67_cosmo@b414724,
    # architecture/cosmos_state_ladder.py Trinity). 'dyn12' = exact old model.
    state_mode: str = 'dyn12'
    # 2026-10-23 additive: optional routed 54D conditioning (12D + 42D slots) with a learnable
    # per-slot gain that starts at ZERO (identical logits at upgrade). Off = exact old model.
    cond54: bool = False
    # 2026-11-19 additive (H1 probe on pin 43504): a uniform offset on the state logits mostly
    # cancels inside StateAttention's pairwise-distance kernel, so condition54 reached the logits
    # at ~1e-7 nats/token. cond54_direct adds a ZERO-initialised linear path from condition54
    # into the token stream (identical logits at upgrade). Off = exact old model.
    cond54_direct: bool = False
    # 2026-12-20 additive: explicit FFN hidden width for function-preserving
    # width growth. 0 = derived phi width, exact old model and config bytes.
    ffn_hidden: int = 0
    # 2026-12-21 additive: Trinity body width for function-preserving body
    # growth past the starting 42 slots. 42 = exact old model, shapes and
    # config bytes. No ceiling: grow_body raises it on candidate copies
    # only, the pin checkpoint is never widened in place.
    body_dim: int = 42
    # 2026-12-25 additive: step-signal conditioning slots past the state
    # width (cond62 slots 54-61 at body 42: pin step, cycle, runner t
    # and phase, round phase, lessons). Only the cond_in input widens;
    # cond_gain stays at the state width and the new cond_in columns
    # start at zero, so logits are identical at upgrade. 0 = exact old
    # model, shapes and config bytes.
    cond_extra_dim: int = 0

    def __post_init__(self):
        if type(self.hebbian) is not bool or type(self.hebbian_dim) is not int or self.hebbian_dim<1:
            raise ValueError('invalid hebbian configuration')
        if not 0<self.hebbian_decay<1 or not 0<self.hebbian_rate<=1:
            raise ValueError('invalid hebbian decay/rate')
        for name in ['vocab_size','d_model','n_heads','n_layers','max_seq_len','state_dim']:
            if type(getattr(self,name)) is not int or getattr(self,name)<1:
                raise ValueError(f'invalid {name}')
        if self.d_model % self.n_heads or (self.d_model//self.n_heads)%2:
            raise ValueError('heads must divide width and have an even rotary dimension')
        if self.state_mode not in {'dyn12','tri'}: raise ValueError('state_mode must be dyn12 or tri')
        if type(self.cond54) is not bool or (self.cond54 and self.state_mode!='tri'): raise ValueError('cond54 needs state_mode tri')
        if type(self.cond54_direct) is not bool or (self.cond54_direct and not self.cond54): raise ValueError('cond54_direct needs cond54')
        if self.state_dim != 12: raise ValueError('this architecture implements dyn12 only')
        if type(self.ffn_hidden) is not int or self.ffn_hidden<0: raise ValueError('invalid ffn_hidden')
        if type(self.body_dim) is not int or self.body_dim<42: raise ValueError('body_dim starts at 42 and only grows')
        if self.body_dim!=42 and self.state_mode!='tri': raise ValueError('body_dim growth needs state_mode tri')
        if type(self.cond_extra_dim) is not int or self.cond_extra_dim<0: raise ValueError('invalid cond_extra_dim')
        if self.cond_extra_dim and not self.cond54_direct: raise ValueError('cond_extra_dim needs cond54_direct')
        if self.attention_mode not in {'dyn12','standard','zero_gate','frozen_state','shuffled_state'}:
            raise ValueError('unsupported attention mode')
        if not 0 < self.gate_init < 1 or not math.isfinite(self.sigma_init) or self.sigma_init <= 0:
            raise ValueError('invalid gate or bandwidth')
        if not 0 <= self.dropout < 1 or not 0 < self.state_dt <= 1:
            raise ValueError('invalid dropout or state time step')

    def to_dict(self):
        d=asdict(self)
        if not self.hebbian:  # keep config.json byte-identical for non-Hebbian checkpoints
            for k in ('hebbian','hebbian_dim','hebbian_decay','hebbian_rate'): d.pop(k)
        if self.state_mode=='dyn12': d.pop('state_mode')
        if not self.cond54: d.pop('cond54')  # byte-identical config.json for non-conditioned checkpoints
        if not self.cond54_direct: d.pop('cond54_direct')  # byte-identical config.json without the direct path
        if not self.ffn_hidden: d.pop('ffn_hidden')  # byte-identical config.json at derived width
        if self.body_dim==42: d.pop('body_dim')  # byte-identical config.json at the starting body
        if not self.cond_extra_dim: d.pop('cond_extra_dim')  # byte-identical config.json without step slots
        return d
    @classmethod
    def from_dict(cls, value): return cls(**value)


class RMSNorm(nn.Module):
    def __init__(self, width):
        super().__init__(); self.weight=nn.Parameter(torch.ones(width))
    def forward(self,x):
        xf=x.float()
        return (xf*torch.rsqrt(xf.square().mean(-1,keepdim=True)+1e-6)).to(x.dtype)*self.weight


def rotary(x, positions):
    freq=10000.0**(-torch.arange(0,x.shape[-1],2,device=x.device,dtype=torch.float32)/x.shape[-1])
    angles=positions.float()[:,None]*freq[None,:]
    cos,sin=angles.cos().to(x.dtype)[None,None],angles.sin().to(x.dtype)[None,None]
    a,b=x[...,0::2],x[...,1::2]
    return torch.stack((a*cos-b*sin,a*sin+b*cos),-1).flatten(-2)


class Dyn12(nn.Module):
    def __init__(self,dt):
        super().__init__(); self.dt=dt
        self.k=nn.Parameter(torch.linspace(.05,.20,12))
        self.gamma=nn.Parameter(torch.linspace(.02,.10,12))
    def forward(self,state,omega):
        return torch.tanh(state+self.dt*(self.k*omega.unsqueeze(-1)-self.gamma*state))


class Trinity(nn.Module):
    """Faithful port of the original kit's Trinity (cosmos_state_ladder.py:393-434):
    12D core and body as one coupled system; state is concat(x12,xbody).
    The body starts at 42 slots (x54 total, exact old shapes and math) and
    grows past 42 only through grow_body on a candidate copy.
        dx12/dt = k*Omega - g12*x12 + 0.1*M(body->12) xbody
        dxbody/dt = tanh(drive(h))*(1+tanh(M(12->body)x12))*(1+lam*Omega)
                    - g42*xbody + 0.1*C(xbody)
    Only change: dt comes from config.state_dt (the kit hardcodes 0.1, served default 0.1)."""
    def __init__(self,d_model,dt,body_dim=42):
        super().__init__(); self.dt=dt; self.body_dim=body_dim
        self.k=nn.Parameter(torch.linspace(.05,.20,12))
        self.g12=nn.Parameter(torch.linspace(.02,.10,12))
        self.g42=nn.Parameter(torch.full((body_dim,),.05))
        self.drive=nn.Linear(d_model,body_dim)
        self.C=nn.Linear(body_dim,body_dim,bias=False)
        self.m42_12=nn.Linear(body_dim,12,bias=False)
        self.m12_42=nn.Linear(12,body_dim,bias=False)
        self.lam=nn.Parameter(torch.tensor(.5))
    def forward(self,state,h,omega):
        x12,x42=state[...,:12],state[...,12:]; om=omega[...,None]
        gain=1.0+torch.tanh(self.m12_42(x12))
        d12=self.k*om-self.g12*x12+0.1*self.m42_12(x42)
        d42=torch.tanh(self.drive(h))*gain*(1.0+self.lam*om)-self.g42*x42+0.1*self.C(x42)
        return torch.tanh(torch.cat([x12+self.dt*d12,x42+self.dt*d42],-1))


class StateAttention(nn.Module):
    def __init__(self,c):
        super().__init__(); self.config=c
        self.qkv=nn.Linear(c.d_model,3*c.d_model)
        self.proj=nn.Linear(c.d_model,c.d_model)
        self.gate_logit=nn.Parameter(torch.tensor(math.log(c.gate_init/(1-c.gate_init))))
        self.log_sigma=nn.Parameter(torch.tensor(math.log(c.sigma_init)))

    def forward(self,x,state,mask,past=None,return_attention=False):
        c=self.config; b,t,d=x.shape; start=0 if past is None else past['key'].shape[-2]
        q,k,v=self.qkv(x).chunk(3,-1)
        q,k,v=[y.view(b,t,c.n_heads,d//c.n_heads).transpose(1,2) for y in (q,k,v)]
        pos=torch.arange(start,start+t,device=x.device)
        q,k=rotary(q,pos),rotary(k,pos)
        keys=state
        if past is not None:
            k=torch.cat((past['key'],k),-2); v=torch.cat((past['value'],v),-2)
            keys=torch.cat((past['state'],state),1)
        key_pos=torch.arange(k.shape[-2],device=x.device)
        allowed=(key_pos[None,:]<=pos[:,None])[None,None] & mask[:,None,None,:]
        if not bool(allowed.any(-1).all()): raise ValueError('attention row has no valid causal key')
        scores=(q.float()@k.float().transpose(-2,-1))/math.sqrt(d//c.n_heads)
        standard=torch.softmax(scores.masked_fill(~allowed,float('-inf')),-1)
        g=torch.sigmoid(self.gate_logit)
        sigma=self.log_sigma.exp().clamp(1e-4,1e3)
        mode=c.attention_mode
        if mode in {'standard','zero_gate'}:
            mixed=standard; g=g*0
        else:
            # Distance precision follows state precision: float32 serving
            # is bitwise the old path, float64 proof runs stay float64 so
            # function preserving growth can be checked within 1e-12.
            prec=torch.float64 if state.dtype==torch.float64 else torch.float32
            qs,ks=state.to(prec),keys.to(prec)
            if mode=='shuffled_state':
                if not bool(mask.all()): raise ValueError('shuffled-state control requires unpadded input')
                # Each query independently rotates only its own causal prefix.
                # Rotating dimensions alone would preserve all distances and be inert.
                perm=(key_pos[None,:]+(pos[:,None]+1)//2)%(pos[:,None]+1)
                shuffled=ks[:,perm,:]
                distance=(qs[:,:,None,:]-shuffled).square().sum(-1)
            else:
                distance=(qs.square().sum(-1,keepdim=True)+ks.square().sum(-1)[:,None,:]
                          -2*(qs@ks.transpose(-2,-1))).clamp_min(0)
            affinity=torch.softmax((-distance/(2*sigma.square())).masked_fill(~allowed[:,0],float('-inf')),-1)
            mixed=(1-g)*standard+g*affinity[:,None]
        mean=mixed.mean(1)
        entropy=-(mean*mean.clamp_min(1e-30).log()).sum(-1)
        count=allowed[:,0].sum(-1)
        omega=torch.where(count>1,entropy/count.float().log().clamp_min(1e-6),torch.zeros_like(entropy))
        y=F.dropout(mixed,p=c.dropout,training=self.training).to(v.dtype)@v
        y=self.proj(y.transpose(1,2).contiguous().view(b,t,d))
        telemetry={'gate':g.detach(),'sigma':sigma.detach(),'state_norm':state.detach().norm(dim=-1).mean(),
                   'omega_mean':omega.detach().mean()}
        if return_attention: telemetry['attention']=mixed.detach()
        return y,omega,{'key':k,'value':v,'state':keys,'key_mask':mask},telemetry


class HebbianFastWeights(nn.Module):
    """Per-sequence fast-weight memory (ported from closed_loop.py):
    F_t = decay*F_{t-1} + rate * v_t k_t^T, Frobenius-bounded to <=1; read_t = F_{t-1} q_t (causal).
    F is an activation carried in the KV cache: it starts at zero for every new prompt/session and
    is never written back to parameters. The output projection is zero-initialised and scaled by a
    learned gate starting at sigmoid(-4)~0.018, so an upgraded checkpoint starts at identical logits."""
    def __init__(self,c):
        super().__init__(); n=c.hebbian_dim; self.decay=c.hebbian_decay; self.rate=c.hebbian_rate
        self.norm=RMSNorm(c.d_model)
        self.q=nn.Linear(c.d_model,n,bias=False); self.k=nn.Linear(c.d_model,n,bias=False); self.v=nn.Linear(c.d_model,n,bias=False)
        self.out=nn.Linear(n,c.d_model,bias=False)
        self.gate_logit=nn.Parameter(torch.tensor(-4.0))
    def reset_out(self): nn.init.zeros_(self.out.weight)
    def forward(self,x,fast=None):
        b,t,_=x.shape; n=self.q.out_features
        h=self.norm(x); q=torch.tanh(self.q(h)); k=torch.tanh(self.k(h)); v=torch.tanh(self.v(h))
        F_=torch.zeros(b,n,n,device=x.device,dtype=q.dtype) if fast is None else fast
        reads=[]
        for i in range(t):
            reads.append(torch.einsum('bij,bj->bi',F_,q[:,i]))
            F_=self.decay*F_+self.rate*torch.einsum('bi,bj->bij',v[:,i],k[:,i])
            F_=F_/F_.flatten(1).norm(dim=-1).clamp(min=1.0)[:,None,None]
        y=torch.sigmoid(self.gate_logit)*self.out(torch.stack(reads,1))
        return x+y,F_,{'hebbian_gate':torch.sigmoid(self.gate_logit).detach(),'fast_weight_norm':F_.detach().flatten(1).norm(dim=-1).mean()}


class Block(nn.Module):
    def __init__(self,c,final=False):
        super().__init__(); self.n1=RMSNorm(c.d_model); self.n2=RMSNorm(c.d_model)
        self.attn=StateAttention(c)
        hidden=c.ffn_hidden or int(c.d_model*((1+5**.5)/2))
        self.ffn=nn.Sequential(nn.Linear(c.d_model,hidden),nn.GELU(),nn.Linear(hidden,c.d_model))
        self.transition=None if final else (Trinity(c.d_model,c.state_dt,c.body_dim) if c.state_mode=='tri' else Dyn12(c.state_dt))
    def forward(self,x,state,mask,past=None,return_attention=False):
        h=self.n1(x); y,omega,cache,tel=self.attn(h,state,mask,past,return_attention)
        x=x+y
        if self.transition is not None and self.attn.config.attention_mode!='frozen_state':
            state=self.transition(state,h,omega) if isinstance(self.transition,Trinity) else self.transition(state,omega)
        x=x+self.ffn(self.n2(x))
        return x,state,cache,tel


class RawrphosLM(nn.Module):
    def __init__(self,config):
        super().__init__(); self.config=config
        # Memory fix (2026-11-18): when True AND training with grad enabled, each block's
        # forward is recomputed during backward instead of retaining every layer's
        # t x t attention tensors. Plain attribute (not a Parameter/buffer): state_dict,
        # parameter order and config bytes are unchanged, and the math is identical.
        # Default False = exact old behavior everywhere (inference, eval, tests).
        self.grad_checkpointing=False
        # Clock fix (2026-11-18 late): selective checkpointing. With grad_checkpointing on,
        # block i is recomputed in backward only when i % grad_checkpointing_every == 0
        # (1 = every block, the #1001 behavior; 2 = every 2nd block). The other blocks keep
        # their activations as in plain autograd. Plain attribute: no state_dict / config
        # change, and the math is identical whichever blocks are recomputed.
        self.grad_checkpointing_every=1
        self.token=nn.Embedding(config.vocab_size,config.d_model)
        self.state_init=nn.Linear(config.d_model,12)
        self.blocks=nn.ModuleList(Block(config,final=i==config.n_layers-1) for i in range(config.n_layers))
        self.norm=RMSNorm(config.d_model)
        self.apply(self._init)
        # Registered LAST so non-Hebbian parameter order (and optimizer indices) are unchanged.
        if config.hebbian:
            self.hebbian=HebbianFastWeights(config); self.hebbian.reset_out()
        if config.state_mode=='tri':
            self.state_init42=nn.Linear(config.d_model,config.body_dim)
        if config.cond54:
            self.cond_gain=nn.Parameter(torch.zeros(12+config.body_dim))  # registered last: older optimizer indices unchanged
        if config.cond54_direct:
            self.cond_in=nn.Linear(12+config.body_dim+config.cond_extra_dim,config.d_model,bias=False)  # registered after cond_gain: older indices unchanged
            nn.init.zeros_(self.cond_in.weight)  # zero output at upgrade: identical logits
    @staticmethod
    def _init(m):
        if isinstance(m,(nn.Linear,nn.Embedding)):
            nn.init.normal_(m.weight,std=.02)
            if getattr(m,'bias',None) is not None: nn.init.zeros_(m.bias)
    @property
    def state_width(self): return 12+self.config.body_dim if self.config.state_mode=='tri' else 12
    @property
    def cond_width(self): return self.state_width+self.config.cond_extra_dim
    def parameter_count(self): return sum(p.numel() for p in self.parameters())
    def hebbian_parameters(self):
        out=list(self.hebbian.parameters()) if self.config.hebbian else []
        if self.config.state_mode=='tri':  # new Trinity params only; k/g12 continue Dyn12's k/gamma
            out+=list(self.state_init42.parameters())+[p for b in self.blocks if isinstance(b.transition,Trinity)
                for n,p in b.transition.named_parameters() if n not in ('k','g12')]
        if self.config.cond54: out+=[self.cond_gain]
        if self.config.cond54_direct: out+=[self.cond_in.weight]
        return out
    def base_parameters(self):
        ids={id(p) for p in self.hebbian_parameters()}
        return [p for p in self.parameters() if id(p) not in ids]

    def forward(self,input_ids,targets=None,attention_mask=None,past_key_values=None,use_cache=False,
                control_vector=None,return_attention=False,condition54=None,*,loop46=None,context_memory=None):
        c=self.config
        if input_ids.ndim!=2 or input_ids.dtype!=torch.long or input_ids.shape[1]<1:
            raise ValueError('input_ids must be a nonempty rank-2 int64 tensor')
        if bool(((input_ids<0)|(input_ids>=c.vocab_size)).any()): raise ValueError('token outside vocabulary')
        b,t=input_ids.shape; start=0
        if past_key_values is not None:
            if len(past_key_values)!=c.n_layers: raise ValueError('cache layer count mismatch')
            start=past_key_values[0]['key'].shape[-2]
            for cache in past_key_values:
                shape=(b,c.n_heads,start,c.d_model//c.n_heads)
                if cache['key'].shape!=shape or cache['value'].shape!=shape or cache['state'].shape!=(b,start,self.state_width):
                    raise ValueError('cache shape mismatch')
        if start+t>c.max_seq_len: raise ValueError('context limit exceeded')
        if attention_mask is None:
            attention_mask=torch.ones((b,start+t),device=input_ids.device,dtype=torch.bool)
        else:
            if attention_mask.shape!=(b,start+t) or not bool(((attention_mask==0)|(attention_mask==1)).all()):
                raise ValueError('attention_mask must be binary and cover complete cache plus input')
            attention_mask=attention_mask.bool()
        if past_key_values is not None and any(not torch.equal(x['key_mask'],attention_mask[:,:start]) for x in past_key_values):
            raise ValueError('cached mask cannot change')
        x=self.token(input_ids); state_logits=self.state_init(x)
        if c.state_mode=='tri': state_logits=torch.cat([state_logits,self.state_init42(x)],-1)
        state=torch.tanh(state_logits)
        if control_vector is not None:
            if control_vector.shape!=(b,12) or not bool(torch.isfinite(control_vector).all()) or bool((control_vector.abs()>1).any()):
                raise ValueError('external state must be finite [batch,12] in [-1,1]')
            # tri: the 12 control scalars drive x12 only; x42 gets zero external input.
            if c.state_mode=='tri': control_vector=torch.cat([control_vector,control_vector.new_zeros(b,c.body_dim)],-1)
            state=torch.tanh(state_logits+control_vector.to(state)[:,None,:])
        if condition54 is not None:
            if not c.cond54: raise ValueError('this model does not declare cond54')
            # Width contract: the state width alone (54 at body 42) pads
            # the step slots with exact zeros, or the full cond_width
            # (62 with step slots). Anything else is refused, never
            # truncated. cond_gain reads the state slots only; the step
            # slots reach the token stream through cond_in alone.
            if condition54.ndim!=2 or condition54.shape[0]!=b or condition54.shape[1] not in (self.state_width,self.cond_width) or not bool(torch.isfinite(condition54).all()) or bool((condition54.abs()>1).any()):
                raise ValueError(f'condition54 must be finite [batch,{self.state_width}] or [batch,{self.cond_width}] in [-1,1]')
            cond_full=condition54
            if condition54.shape[1]<self.cond_width:
                cond_full=torch.cat([condition54,condition54.new_zeros(b,self.cond_width-condition54.shape[1])],-1)
            # routed slots (masked slots are exactly 0.0 upstream) scaled by the learned per-slot gain
            ext=control_vector.to(state)[:,None,:] if control_vector is not None else 0.
            state=torch.tanh(state_logits+ext+(self.cond_gain.to(state)*cond_full[:,:self.state_width].to(state))[:,None,:])
            # direct path (cond54_direct): the same routed vector into every position's token stream,
            # so the 12D reaches the mouth without passing the distance kernel (masked slots are 0.0).
            if c.cond54_direct:
                if c.cond_extra_dim:
                    # Split matmul: the state slice keeps the exact old
                    # Linear shape, so a zero-init step upgrade is
                    # bit-identical (a single 62-wide matmul changes
                    # float reduction order and moves logits ~1e-8).
                    x=x+F.linear(cond_full[:,:self.state_width].to(x),self.cond_in.weight[:,:self.state_width])[:,None,:]
                    x=x+F.linear(cond_full[:,self.state_width:].to(x),self.cond_in.weight[:,self.state_width:])[:,None,:]
                else:
                    x=x+self.cond_in(cond_full.to(x))[:,None,:]
        if c.attention_mode=='frozen_state': state=state.detach()
        caches=[]; telemetry=[]
        for i,block in enumerate(self.blocks):
            if self.grad_checkpointing and self.training and torch.is_grad_enabled() \
               and past_key_values is None and not use_cache and not return_attention \
               and i % max(1,int(self.grad_checkpointing_every)) == 0:
                x,state,cache,tel=torch.utils.checkpoint.checkpoint(
                    block,x,state,attention_mask,None,False,use_reentrant=False)
            else:
                x,state,cache,tel=block(x,state,attention_mask,None if past_key_values is None else past_key_values[i],return_attention)
            if use_cache: caches.append(cache)
            telemetry.append(tel)
        # Optional per-call sidecar. No module registration or pin mutation.
        if loop46 is not None:
            if (len(self.blocks), self.state_width, self.cond_width, c.hebbian_dim) != (46,54,62,32) or not c.hebbian:
                raise ValueError('loop46 requires the 46/54/62/32 house')
            if not bool(attention_mask.all()):
                raise ValueError('loop46 requires unpadded token batches')
            x,loop_receipt=loop46(x,state)
            telemetry.append(loop_receipt)
        if c.hebbian:
            fast=None if past_key_values is None else past_key_values[-1].get('hebbian_fast')
            if past_key_values is not None and fast is None: raise ValueError('hebbian cache missing fast weights')
            x,fast,htel=self.hebbian(x,fast)
            if use_cache: caches[-1]=dict(caches[-1],hebbian_fast=fast)
            telemetry.append(htel)
        # Opt-in local research read, no extra writes and no default routing.
        if context_memory is not None:
            from beastbox.zeref_synaptic_consolidation import ContextMemoryRead,PhaseMemoryRead
            if (len(self.blocks),self.state_width,self.cond_width,c.hebbian_dim)!=(46,54,62,32) or not c.hebbian or not isinstance(context_memory,(ContextMemoryRead,PhaseMemoryRead)):
                raise ValueError('context memory requires the native house and an explicit scoped read')
            x=context_memory.apply(x)
        logits=F.linear(self.norm(x),self.token.weight)
        loss=None
        if targets is not None:
            if targets.shape!=input_ids.shape: raise ValueError('targets must already be shifted and match input shape')
            if not bool((targets!=-100).any()): raise ValueError('no supervised tokens')
            loss=F.cross_entropy(logits.float().reshape(-1,c.vocab_size),targets.reshape(-1),ignore_index=-100)
        return {'logits':logits,'loss':loss,'past_key_values':caches if use_cache else None,'telemetry':telemetry}


def upgrade_to_hebbian(model,dim=32):
    """Return a Hebbian-enabled copy of a non-Hebbian model. Every existing tensor is copied
    exactly; only hebbian.* is new (zero output => identical logits at upgrade time)."""
    if model.config.hebbian: return model
    cfg=RawrphosConfig.from_dict(dict(asdict(model.config),hebbian=True,hebbian_dim=dim))
    new=RawrphosLM(cfg)
    missing,unexpected=new.load_state_dict(model.state_dict(),strict=False)
    if unexpected or any(not k.startswith('hebbian.') for k in missing):
        raise ValueError('hebbian upgrade may only add hebbian.* parameters')
    return new


def upgrade_to_trinity(model):
    """Return a state_mode='tri' copy of a dyn12 model with IDENTICAL outputs at upgrade:
    Trinity.k/g12 copy Dyn12.k/gamma; state_init42 and Trinity.drive are zeroed so x42 stays 0
    (then d42=0, M(42->12)x42=0, distances unchanged) until training moves drive."""
    if model.config.state_mode=='tri': return model
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(model.config),state_mode='tri')))
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        k2=k.replace('transition.gamma','transition.g12')
        if k2 not in tgt: raise ValueError(f'unexpected key {k}')
        tgt[k2]=v.clone()
    for k in tgt:
        if k.startswith('state_init42.') or '.transition.drive.' in k: tgt[k]=torch.zeros_like(tgt[k])
    new.load_state_dict(tgt); return new


def upgrade_to_cond54(model):
    """Return a cond54 copy of a tri model with IDENTICAL outputs at upgrade: only cond_gain is new
    and it starts at zero, so routed conditioning has no effect until training moves it."""
    if model.config.cond54: return model
    if model.config.state_mode!='tri': raise ValueError('cond54 upgrade needs a tri model')
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(model.config),cond54=True)))
    missing,unexpected=new.load_state_dict(model.state_dict(),strict=False)
    if unexpected or missing!=['cond_gain']: raise ValueError('cond54 upgrade may only add cond_gain')
    return new


def upgrade_to_cond54_direct(model):
    """Return a cond54_direct copy of a cond54 model with IDENTICAL outputs at upgrade: only
    cond_in is new and its weight starts at zero."""
    if model.config.cond54_direct: return model
    if not model.config.cond54: raise ValueError('cond54_direct upgrade needs a cond54 model')
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(model.config),cond54_direct=True)))
    missing,unexpected=new.load_state_dict(model.state_dict(),strict=False)
    if unexpected or missing!=['cond_in.weight']: raise ValueError('cond54_direct upgrade may only add cond_in')
    return new


def upgrade_to_cond62(model,extra_dim=8):
    """Return a step-slot copy of a cond54_direct model with IDENTICAL
    outputs at upgrade: cond_in gains extra_dim zero columns past the
    state slots, cond_gain keeps the state width, and every other
    tensor is copied exactly. A 54-wide condition pads the new slots
    with zeros; a 62-wide condition reads them through cond_in only.
    Loads an old checkpoint (for example pin 55024) unchanged in
    function until training moves the new columns."""
    if type(extra_dim) is not int or extra_dim<1: raise ValueError('cond62 upgrade adds >=1 step slots')
    if model.config.cond_extra_dim==extra_dim: return model
    if model.config.cond_extra_dim: raise ValueError('cond62 upgrade from a different cond_extra_dim is refused')
    if not model.config.cond54_direct: raise ValueError('cond62 upgrade needs cond54_direct')
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(model.config),cond_extra_dim=extra_dim)))
    ref=next(model.parameters()); new=new.to(device=ref.device,dtype=ref.dtype)
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        if k not in tgt: raise ValueError(f'unexpected key {k}')
        if tgt[k].shape==v.shape:
            tgt[k]=v.clone()
        elif k=='cond_in.weight' and tgt[k].shape==(v.shape[0],v.shape[1]+extra_dim):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:,:v.shape[1]]=v
        else:
            raise ValueError(f'cond62 upgrade may only widen cond_in ({k})')
    new.load_state_dict(tgt); return new

def tick_synapse_update(model,pre_spark,pre_step,post,eta=2e-4,decay=1e-3,
                        delta_norm_cap=0.002,block_norm_caps=(0.25,0.15),
                        round_net_cap=0.02,trace_state=None,tick_id=None,
                        spark_age_s=None,runner_age_s=None,
                        learning_event=True,dropped=None):
    """Bounded Hebbian tick synapse into cond_in columns 18-53 and 54-61.

    Cory 2026-12-25: sparks and ticks inject into the weights as she
    learns, like synapses, 12D synaptic theory. Audit D verdict: ticks
    wrote no weights anywhere (runner state only, injector blend
    attested not applied, heartbeat never learning, prime Hebbian
    receipt only), so this is the write path, during learning only.

    Per-row covariance delta, kappa timing from tick phase:

        delta = eta * mean_i kappa_i outer(post_i_c, pre_i_c)
              + eta * outer(post_mean_c, trace_a)
              - decay * W_block
        kappa_i = 0.5 + 0.5 cos(phase57_58 - phase59_60)

    pre_spark rows are [36] or [B,36] (12D spark state, derivative,
    respark), pre_step [8] or [B,8] (pin step, cycle, runner t and
    phase slots 57-58, round phase slots 59-60, lessons), post rows
    [d_model] or [B,d_model] are hidden activity at the cond_in
    injection point, centered and unit-normalized here. Dropped rows
    are exact zero and counted. The 44-wide eligibility trace a arms
    on a tick with no weight move (learning_event False), decays by
    rho 0.98 per tick with norm cap 1, and a learning event spends
    it, then halves it. A duplicate tick_id arms nothing and spends
    nothing. Stale spark (age over 180s) zeroes the spark pre and
    stale runner (age over 480s) zeroes runner slots, both labeled,
    delta exactly zero for that source. Caps: eta 2e-4, per-step
    joint delta norm 0.002 across both blocks, per-round path
    budget 0.02 per block: the sum of applied delta norms (path
    length, not net displacement; cancelling moves still spend
    budget), tracked in trace_state as round_path_* with the
    legacy round_net_* keys kept as aliases. The budget bounds
    tick-synapse movement only; optimizer movement of the same
    columns is separate and not charged here. Block norm caps
    0.25 spark and 0.15 step yield to a larger pre-existing
    baseline norm (trained columns are never shrunk by this
    update); the effective cap is receipted per block. Decay 1e-3.
    Tick-only net displacement from the round start is tracked as a signed
    float64 sum of representable updates and independently capped per block.
    The stricter path budget remains, so reversals never replenish budget.
    Optimizer motion is not included in this tick-only displacement.
    Applied requires joint norm strictly above 1e-9; tiny moves are not written.
    Only cond_in columns 18-53 and the step columns move. Serving
    never calls this on pinned weights; gate scoring is unconditioned
    and unchanged. Receipt carries per-source intended and applied
    delta norms, block norms before and after, kappa mean, pre and
    post norms, trace norm, ages, labels, zero reason, and read-path
    drive norm, signed projection/cosine and exact net displacement.
    """
    receipt={'schema':'zeref-tick-synapse/v1','eta':float(eta),
             'decay':float(decay),'delta_norm_cap':float(delta_norm_cap),
             'round_net_cap':float(round_net_cap),
             'round_path_cap':float(round_net_cap),
             'round_path_semantics':'sum_of_applied_delta_norms_per_block',
             'applied_threshold':1e-9,
             'round_displacement_semantics':'signed_sum_of_actual_tick_deltas_from_round_start_excluding_optimizer',
             'applied_delta_norm':0.0,
             'block_norm_caps':[float(block_norm_caps[0]),float(block_norm_caps[1])],
             'tick_id':tick_id,'spark_age_seconds':spark_age_s,
             'runner_age_seconds':runner_age_s,
             'spark_label':'SIMULATED state/derivative, RECORDED-derived respark',
             'step_label':'DERIVED pin/cycle/round/lessons, RECORDED-derived runner',
             'kappa_mean':None,'pre_norm':0.0,'post_norm':0.0,
             'trace_norm_before':0.0,'trace_norm_after':0.0,
             'read_path_drive_norm':0.0,'dropped_rows':0,'rows':0,
             'spark_columns_18_53_intended_delta_norm':0.0,
             'step_columns_54_61_intended_delta_norm':0.0,
             'spark_columns_18_53_delta_norm':0.0,
             'step_columns_54_61_delta_norm':0.0,
             'spark_block_norm_before':0.0,'spark_block_norm_after':0.0,
             'step_block_norm_before':0.0,'step_block_norm_after':0.0,
             'clip_factor':1.0,'applied':False,'label':'ABSENT',
             'zero_reason':None}
    if not getattr(model.config,'cond54_direct',False):
        receipt['label']='NO_COND_IN'; receipt['zero_reason']='no_cond_in'
        return receipt
    weight=model.cond_in.weight
    extra=int(model.config.cond_extra_dim or 0)
    def rows(value,width,name):
        vec=torch.as_tensor(value,dtype=weight.dtype,device=weight.device)
        if vec.ndim==1: vec=vec[None,:]
        if vec.ndim!=2 or vec.shape[1]!=width:
            raise ValueError(f'tick synapse {name} must be [{width}] or [batch,{width}]')
        return vec
    pre_spark=rows(pre_spark,36,'pre_spark')
    pre_step=rows(pre_step,extra,'pre_step') if extra else torch.zeros(
        pre_spark.shape[0],0,dtype=weight.dtype,device=weight.device)
    post=rows(post,weight.shape[0],'post')
    batch=pre_spark.shape[0]
    if pre_step.shape[0]!=batch or post.shape[0]!=batch:
        raise ValueError('tick synapse row counts must match')
    for name,vec in (('pre_spark',pre_spark),('pre_step',pre_step),('post',post)):
        if not bool(torch.isfinite(vec).all()):
            raise ValueError(f'tick synapse {name} must be finite')
    if bool((pre_spark.abs()>1).any()) or bool((pre_step.abs()>1).any()):
        raise ValueError('tick synapse pre must be in [-1,1]')
    receipt['rows']=int(batch)
    keep=torch.ones(batch,dtype=torch.bool,device=weight.device)
    if dropped is not None:
        dropped_t=torch.as_tensor(dropped,dtype=torch.bool,device=weight.device).flatten()
        if dropped_t.shape!=(batch,):
            raise ValueError('tick synapse dropped mask must match rows')
        keep=~dropped_t
        receipt['dropped_rows']=int(dropped_t.sum())
    pre_spark=pre_spark.clone(); pre_step=pre_step.clone()
    pre_spark[~keep]=0.0; pre_step[~keep]=0.0
    zero_reasons=[]
    if spark_age_s is not None and not (0.0 <= float(spark_age_s) <= 180.0):
        pre_spark[:]=0.0; zero_reasons.append('spark_stale')
    runner_stale = (extra>=5 and runner_age_s is not None
                    and not (0.0 <= float(runner_age_s) <= 480.0))
    if runner_stale:
        pre_step[:,2:5]=0.0; zero_reasons.append('runner_stale')
    state=trace_state if isinstance(trace_state,dict) else {}
    trace=state.get('trace')
    if not isinstance(trace,torch.Tensor) or trace.shape!=(36+extra,):
        trace=torch.zeros(36+extra,dtype=weight.dtype,device=weight.device)
    trace=trace.to(device=weight.device,dtype=weight.dtype).clone()
    receipt['trace_norm_before']=float(trace.norm())
    receipt['spark_block_norm_before']=float(weight[:,18:54].norm())
    receipt['spark_block_norm_after']=receipt['spark_block_norm_before']
    if extra:
        receipt['step_block_norm_before']=float(
            weight[:,model.state_width:model.state_width+extra].norm())
        receipt['step_block_norm_after']=receipt['step_block_norm_before']
    pre_mean=torch.cat([pre_spark,pre_step],1).mean(0) if batch else trace.clone()
    receipt['pre_norm']=float(pre_mean.norm())
    with torch.no_grad():
        drive=weight[:,18:54]@pre_spark.mean(0)
        if extra:
            drive=drive+weight[:,model.state_width:model.state_width+extra]@pre_step.mean(0)
        receipt['read_path_drive_norm']=float(drive.norm())
    if tick_id is not None and state.get('last_tick_id')==tick_id:
        receipt['zero_reason']='duplicate_tick'
        receipt['trace_norm_after']=receipt['trace_norm_before']
        return receipt
    # Arm the eligibility trace: rho decay, add tick pre, norm cap 1.
    trace=0.98*trace+pre_mean
    if runner_stale:
        trace[38:41]=0.0
    if 'spark_stale' in zero_reasons:
        trace[:36]=0.0
    trace_norm=float(trace.norm())
    if trace_norm>1.0: trace=trace/trace_norm
    state['trace']=trace.clone()
    if tick_id is not None: state['last_tick_id']=tick_id
    if not learning_event:
        receipt['label']='ARMED'
        receipt['zero_reason']='tick_armed_no_learning_event'
        receipt['trace_norm_after']=float(trace.norm())
        return receipt
    # Centered per-row covariance with kappa phase timing.
    post_c=post-post.mean(0,keepdim=True)
    post_c[~keep]=0.0
    post_norms=post_c.norm(dim=1,keepdim=True)
    post_unit=torch.where(post_norms>0,post_c/post_norms.clamp(min=1e-12),
                          torch.zeros_like(post_c))
    receipt['post_norm']=float(post_c.norm(dim=1).mean()) if batch else 0.0
    if extra>=7:
        # cos(phase57_58 - phase59_60) from sin/cos slot pairs.
        a=pre_step[:,3:5]; b=pre_step[:,5:7]
        denom=(a.norm(dim=1)*b.norm(dim=1)).clamp(min=1e-12)
        cos_diff=((a*b).sum(1)/denom).clamp(-1.0,1.0)
        kappa=0.5+0.5*cos_diff
    else:
        kappa=torch.ones(batch,dtype=weight.dtype,device=weight.device)
    kappa=torch.where(keep,kappa,torch.zeros_like(kappa))
    receipt['kappa_mean']=float(kappa[keep].mean()) if bool(keep.any()) else 0.0
    post_mean=post_c.mean(0)
    post_mean_norm=float(post_mean.norm())
    post_mean_unit=(post_mean/post_mean_norm if post_mean_norm>0
                    else torch.zeros_like(post_mean))
    blocks=[('spark',slice(18,54),pre_spark,trace[:36],0),
            ('step',slice(model.state_width,model.state_width+extra),
             pre_step,trace[36:],1)] if extra else [
            ('spark',slice(18,54),pre_spark,trace[:36],0)]
    intended={}
    total_sq=0.0
    for name,cols,pre,trace_block,cap_index in blocks:
        pre_c=pre-pre.mean(0,keepdim=True)
        pre_c[~keep]=0.0
        cov=(post_unit*kappa[:,None]).T@pre_c/max(1,int(keep.sum()))
        delta=float(eta)*cov+float(eta)*torch.outer(post_mean_unit,trace_block)
        delta=delta-float(decay)*weight[:,cols].detach()
        # A stale runner must not move through trace or weight decay.
        if name=='step' and runner_stale:
            delta[:,2:5]=0.0
        if float(pre.abs().max())==0.0:
            delta=torch.zeros_like(delta)
            zero_reasons.append(name+'_absent_or_stale')
        intended[name]=(cols,delta,cap_index)
        total_sq+=float(delta.square().sum())
        receipt[name+'_columns_'+('18_53' if name=='spark' else '54_61')
                +'_intended_delta_norm']=float(delta.norm())
    total_norm=math.sqrt(total_sq)
    clip=1.0
    if total_norm>float(delta_norm_cap):
        clip=float(delta_norm_cap)/total_norm
    receipt['clip_factor']=clip
    applied_so_far=0.0
    receipt['cap_retries']={}
    with torch.no_grad():
        for name,(cols,delta,cap_index) in intended.items():
            delta=delta*clip
            # Per-round path budget per block (sum of applied
            # norms), tracked in trace_state. Legacy round_net_*
            # keys are read and written as aliases of round_path_*.
            net_key='round_net_'+name
            net=float(state.get('round_path_'+name,
                                state.get(net_key,0.0)) or 0.0)
            room=max(0.0,float(round_net_cap)-net)
            delta_norm=float(delta.norm())
            if delta_norm>room:
                delta=delta*(room/delta_norm) if delta_norm>0 else delta
                if room==0.0: zero_reasons.append(name+'_round_net_cap')
            before=weight[:,cols].clone()
            # Preserve the path guard and additionally cap exact signed
            # tick-only displacement. Historical scalar-only trace state
            # cannot tell us its prior direction; path room is conservative.
            displacement_key='round_tick_displacement_'+name
            previous=state.get(displacement_key)
            legacy_unknown=bool(state.get('round_displacement_legacy_prefix_'+name,False))
            if previous is None:
                previous=torch.zeros_like(before,dtype=torch.float64)
                legacy_unknown=legacy_unknown or net>0.0
            elif (not isinstance(previous,torch.Tensor)
                    or previous.shape!=before.shape or not bool(torch.isfinite(previous).all())):
                raise ValueError('invalid round tick displacement state')
            previous=previous.to(device=weight.device,dtype=torch.float64)
            state['round_displacement_legacy_prefix_'+name]=legacy_unknown
            receipt[name+'_round_displacement_complete']=not legacy_unknown
            receipt[name+'_round_displacement_before']=float(previous.norm())
            original=intended[name][1].double()
            actual=torch.zeros_like(previous)
            # Project in the destination dtype, then measure the actual
            # representable move in float64. Clipping the input alone can
            # overspend a nearly exhausted round by one float32 increment.
            baseline=before.double()
            cap=max(float(block_norm_caps[cap_index]),float(baseline.norm()))
            receipt[name+'_effective_block_norm_cap']=cap
            receipt[name+'_baseline_exceeds_block_cap']=bool(
                float(baseline.norm())>float(block_norm_caps[cap_index]))
            receipt[name+'_round_path_before']=net
            for retry in range(9):
                proposal=before+delta
                block_norm=float(proposal.double().norm())
                if block_norm>cap:
                    proposal=proposal*(cap/block_norm)
                if name=='step' and runner_stale:
                    proposal[:,2:5]=before[:,2:5]
                proposed_delta=proposal.double()-baseline
                applied_norm=float(proposed_delta.norm())
                joint=math.hypot(applied_so_far,applied_norm)
                if (joint<=float(delta_norm_cap) and net+applied_norm<=float(round_net_cap)
                        and float((previous+proposed_delta).norm())<=float(round_net_cap)
                        and float(proposal.double().norm())<=cap):
                    if applied_norm>receipt['applied_threshold']:
                        weight[:,cols].copy_(proposal)
                        actual=proposed_delta
                        applied_so_far=joint
                    else:
                        if applied_norm>0.0:
                            zero_reasons.append(name+'_below_applied_threshold')
                        applied_norm=0.0
                    break
                # Leave headroom for quantization. Never clamp a reported
                # norm to hide a move that the destination actually made.
                delta=delta*(0.999 if retry==0 else 0.5)
            else:
                applied_norm=0.0
                zero_reasons.append(name+'_no_representable_move_within_cap')
            receipt['cap_retries'][name]=retry
            state['round_path_'+name]=net+applied_norm
            state[net_key]=net+applied_norm
            receipt[name+'_round_path_after']=net+applied_norm
            displacement=previous+actual
            state[displacement_key]=displacement
            receipt[name+'_round_displacement_after']=float(displacement.norm())
            intended_norm=float(original.norm())
            signed_dot=float((original*actual).sum())
            receipt[name+'_intended_applied_dot']=signed_dot
            receipt[name+'_intended_applied_cosine']=(
                max(-1.0,min(1.0,signed_dot/(intended_norm*applied_norm)))
                if intended_norm>0.0 and applied_norm>0.0 else None)
            prefix=name+'_columns_'+('18_53' if name=='spark' else '54_61')
            receipt[prefix+'_delta_norm']=applied_norm
            receipt[name+'_block_norm_after']=float(weight[:,cols].norm())
    # Spend the trace: halve after a learning event.
    state['trace']=(trace*0.5).clone()
    receipt['trace_norm_after']=float(state['trace'].norm())
    applied_total=math.hypot(receipt['spark_columns_18_53_delta_norm'],
                             receipt['step_columns_54_61_delta_norm'])
    receipt['applied_delta_norm']=applied_total
    receipt['applied']=applied_total>receipt['applied_threshold']
    if receipt['applied']:
        receipt['label']=('spark SIMULATED plus respark RECORDED-derived pre, '
                          'step DERIVED and RECORDED-derived pre, Hebbian '
                          'covariance plus eligibility trace delta')
    else:
        receipt['label']='ABSENT'
        receipt['zero_reason']=';'.join(zero_reasons) or 'zero_delta'
    if zero_reasons and receipt['applied']:
        receipt['zero_reason']=';'.join(zero_reasons)
    return receipt

def tick_synapse_checkpoint_receipt(model,round_start=None,expected_sha256=None):
    """Measure the kept tensor, not the terminal training-loop counter.

    Round-start displacement here includes optimizer and tick updates (and
    EMA, if selected). It does not isolate a causal tick contribution. The
    signed tick-only budget is independently measured by tick_synapse_update.
    """
    weight=model.cond_in.weight.detach()
    bands={'spark':weight[:,18:54],
           'step':weight[:,model.state_width:model.state_width+int(model.config.cond_extra_dim or 0)]}
    h=hashlib.sha256()
    out={'schema':'zeref-tick-synapse-checkpoint/v1',
         'displacement_semantics':'actual_kept_weights_minus_round_start_includes_optimizer_and_ema'}
    for name,block in bands.items():
        h.update(name.encode())
        h.update(str(tuple(block.shape)).encode())
        h.update(str(block.dtype).encode())
        h.update(block.cpu().contiguous().reshape(-1).view(torch.uint8).numpy().tobytes())
        out[name+'_block_norm']=float(block.double().norm())
        if round_start is not None:
            start=(round_start[:,18:54] if name=='spark' else
                   round_start[:,model.state_width:model.state_width+int(model.config.cond_extra_dim or 0)])
            out[name+'_total_displacement_from_round_start']=float(
                (block.double()-start.to(device=block.device,dtype=torch.float64)).norm())
    out['weights_sha256']=h.hexdigest()
    if expected_sha256 is not None:
        out['expected_weights_sha256']=expected_sha256
        out['hash_verified']=out['weights_sha256']==expected_sha256
        if not out['hash_verified']:
            raise ValueError('tick synapse checkpoint block hash mismatch')
    return out

def grow_depth(model,add=2):
    """Function-preserving (Net2Net-style) depth growth for repeatable capacity expansion.
    Every existing tensor is copied exactly; `add` new blocks are appended whose attention
    output projection and MLP output layer are zero, so each new block is an identity residual
    and logits are IDENTICAL at growth time. The old final block gains a state transition
    (copied from block 0); its state only feeds the zero-output new blocks. Returns
    (grown_model, new_parameter_ids) so trainers can give new params fresh optimizer moments."""
    if type(add) is not int or add<1: raise ValueError('grow_depth adds >=1 blocks (no size cap; physical limits are checked by the trigger)')
    c=model.config; n=c.n_layers
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(c),n_layers=n+add)))
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        if k not in tgt or tgt[k].shape!=v.shape: raise ValueError(f'growth may only add parameters ({k})')
        tgt[k]=v.clone()
    for k in tgt:
        if k.startswith(f'blocks.{n-1}.transition.'): tgt[k]=sd[k.replace(f'blocks.{n-1}.','blocks.0.',1)].clone()
        if any(k.startswith(f'blocks.{i}.') for i in range(n,n+add)) and ('.attn.proj.' in k or '.ffn.2.' in k):
            tgt[k]=torch.zeros_like(tgt[k])
    new.load_state_dict(tgt)
    fresh={id(p) for name,p in new.named_parameters()
           if name.startswith(f'blocks.{n-1}.transition.') or any(name.startswith(f'blocks.{i}.') for i in range(n,n+add))}
    return new,fresh


def _ffn_hidden(config):
    return config.ffn_hidden or int(config.d_model*((1+5**.5)/2))

def grow_width(model,add_hidden=32):
    """Function-preserving FFN width growth. New hidden units have
    deterministic small-random input rows, zero bias and zero output
    columns, so logits are IDENTICAL at growth time (zero output columns
    gate them) while gradient into those columns is nonzero. Zero input
    rows plus zero output columns is a saddle with exactly zero gradient
    on both sides, so new units could never wake. Existing tensors keep
    their values in the old slice, and rollback slices the new rows off.
    Returns (grown_model, expanded_parameter_ids). The expanded FFN
    tensors still carry the approved parent slice, so trainers keep them
    in the anchored base optimizer group at base dose, never in the
    unanchored Hebbian-dose group."""
    if type(add_hidden) is not int or add_hidden<1: raise ValueError('grow_width adds >=1 hidden units (no size cap)')
    c=model.config; old=_ffn_hidden(c); new_hidden=old+add_hidden
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(c),ffn_hidden=new_hidden)))
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        if k not in tgt: raise ValueError(f'growth may only expand parameters ({k})')
        if tgt[k].shape==v.shape:
            tgt[k]=v.clone()
        elif k.endswith('.ffn.0.weight') and tgt[k].shape==(new_hidden,c.d_model):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:old]=v
            layer=int(k.split('.')[1])
            gen=torch.Generator().manual_seed(20261220+layer*7919+old*104729+add_hidden)
            tgt[k][old:]=torch.randn(add_hidden,c.d_model,generator=gen,dtype=v.dtype)*.02
        elif k.endswith('.ffn.0.bias') and tgt[k].shape==(new_hidden,):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:old]=v
        elif k.endswith('.ffn.2.weight') and tgt[k].shape==(c.d_model,new_hidden):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:,:old]=v
        else:
            raise ValueError(f'unexpected width growth shape ({k})')
    new.load_state_dict(tgt)
    fresh={id(p) for name,p in new.named_parameters() if '.ffn.0.' in name or '.ffn.2.weight' in name}
    return new,fresh

def grow_vocab(model,add=64):
    """Function-preserving vocab growth. New embedding rows are zero, so
    every old-token logit is IDENTICAL at growth time and new-token logits
    are exactly 0 until training moves them; the tokenizer vocab cap in
    Engine generation keeps untrained rows out of served sampling.
    Returns (grown_model, expanded_parameter_ids). The token tensor
    still carries every approved parent row, so trainers keep it in the
    anchored base optimizer group at base dose, never in the unanchored
    Hebbian-dose group."""
    if type(add) is not int or add<1: raise ValueError('grow_vocab adds >=1 rows (no size cap)')
    c=model.config
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(c),vocab_size=c.vocab_size+add)))
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        if k not in tgt: raise ValueError(f'growth may only expand parameters ({k})')
        if tgt[k].shape==v.shape:
            tgt[k]=v.clone()
        elif k=='token.weight' and tgt[k].shape==(c.vocab_size+add,c.d_model):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:c.vocab_size]=v
        else:
            raise ValueError(f'unexpected vocab growth shape ({k})')
    new.load_state_dict(tgt)
    fresh={id(p) for name,p in new.named_parameters() if name=='token.weight'}
    return new,fresh

def body_slot_sources(parent_body_dim,grown_body_dim):
    """Per-slot source record for body slots added by growth.

    New slots are DERIVED from existing state only: zero state slice, no
    invented measured data. MEASURED is reserved for fresh real device
    input routed through condition54, never for a growth slot.
    """
    return [{'body_slot':i,'state_slot':12+i,'source':'DERIVED',
             'init':'zero state slice, deterministic small output columns',
             'measured':False}
            for i in range(parent_body_dim,grown_body_dim)]

def grow_body(model,add=8):
    """Function-preserving Trinity body growth past the starting 42 slots.

    Candidate copies only: the parent (pin) model is never mutated or
    widened in place, and checkpoint loading stays strict, so a grown
    candidate earns promotion through the same gate or is rolled back.
    Every parent tensor keeps its exact values in the old slice. New
    body slots start at exactly zero state: state_init42 and drive new
    rows are zero, C and m12_42 new rows are zero, cond_gain and
    cond_in new slices are zero, and g42 new entries copy the parent
    decay 0.05. Logits are therefore IDENTICAL at growth time (the new
    state dims are 0 at every position, so attention distances and the
    12D core dynamics do not move). The two output column blocks that
    read the new slots, m42_12 new columns and C old rows new columns,
    get deterministic small values instead of zeros: zero state times
    zero output columns is a saddle with exactly zero gradient on both
    sides, the same trap grow_width documents, so purely zero slices
    could never wake. Small output columns keep outputs identical
    (they multiply zero state) while gradient into drive and
    state_init42 new rows is nonzero from the first training step.
    New slot source is DERIVED, never MEASURED. No size cap.
    Returns (grown_model, expanded_parameter_ids). Expanded tensors
    keep the parameter group they already had before growth, so dose
    parity holds: growth never moves a tensor to a hotter group.
    """
    if type(add) is not int or add<1: raise ValueError('grow_body adds >=1 body slots (no size cap)')
    c=model.config
    if c.state_mode!='tri': raise ValueError('grow_body needs a tri model (upgrade_to_trinity first)')
    old=c.body_dim; new_body=old+add
    new=RawrphosLM(RawrphosConfig.from_dict(dict(asdict(c),body_dim=new_body)))
    ref=next(model.parameters()); new=new.to(device=ref.device,dtype=ref.dtype)
    sd=model.state_dict(); tgt=new.state_dict()
    for k,v in sd.items():
        if k not in tgt: raise ValueError(f'growth may only expand parameters ({k})')
        if tgt[k].shape==v.shape:
            tgt[k]=v.clone()
        elif k in ('state_init42.weight',) or k.endswith(('.transition.drive.weight','.transition.m12_42.weight')):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:old]=v
        elif k in ('state_init42.bias',) or k.endswith(('.transition.drive.bias','.transition.g42')):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:old]=v
            if k.endswith('.transition.g42'): tgt[k][old:]=0.05
        elif k.endswith('.transition.C.weight'):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:old,:old]=v
            layer=int(k.split('.')[1])
            gen=torch.Generator().manual_seed(20261221+layer*7919+old*104729+add)
            tgt[k][:old,old:]=torch.randn(old,add,generator=gen,dtype=v.dtype)*.02
        elif k.endswith('.transition.m42_12.weight'):
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:,:old]=v
            layer=int(k.split('.')[1])
            gen=torch.Generator().manual_seed(20261221+500000+layer*7919+old*104729+add)
            tgt[k][:,old:]=torch.randn(12,add,generator=gen,dtype=v.dtype)*.02
        elif k=='cond_gain':
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:12+old]=v
        elif k=='cond_in.weight':
            # New body slots insert before any step slots, so the step
            # columns keep their values at the end of the vector.
            tgt[k]=torch.zeros_like(tgt[k]); tgt[k][:,:12+old]=v[:,:12+old]
            if c.cond_extra_dim: tgt[k][:,12+new_body:]=v[:,12+old:]
        else:
            raise ValueError(f'unexpected body growth shape ({k})')
    new.load_state_dict(tgt)
    fresh={id(p) for name,p in new.named_parameters()
           if name.startswith('state_init42.') or name in ('cond_gain','cond_in.weight')
           or any(mark in name for mark in ('.transition.g42','.transition.drive.',
                                            '.transition.C.','.transition.m42_12.',
                                            '.transition.m12_42.'))}
    return new,fresh

def checkpoint_sha256(model):
    """Deterministic hash of config plus every state tensor byte.

    Sorted names, dtype and shape ride in the hash, so a rollback that
    changes any parent tensor, shape or config field changes the digest.
    """
    h=hashlib.sha256()
    h.update(json.dumps(model.config.to_dict(),sort_keys=True,
                        separators=(',',':')).encode('utf-8'))
    for name,tensor in sorted(model.state_dict().items()):
        t=tensor.detach().cpu().contiguous()
        h.update(name.encode('utf-8')); h.update(str(t.dtype).encode('utf-8'))
        h.update(json.dumps(list(t.shape)).encode('utf-8'))
        h.update(t.numpy().tobytes())
    return h.hexdigest()

def rollback_growth(grown,parent_config):
    """Slice a grown model back to the parent shape, exactly.

    Inverse of grow_depth, grow_width, grow_vocab and grow_body at
    growth time: added blocks drop, the FFN hidden slice, token rows
    and body slices slice back, and every parent tensor returns byte
    for byte. Anything that is not a pure depth, width, vocab or body
    expansion of the parent config is refused, so a rollback can never
    silently reshape other weights.
    """
    g=grown.config; p=parent_config
    if g.n_layers<p.n_layers or g.vocab_size<p.vocab_size or _ffn_hidden(g)<_ffn_hidden(p) \
            or g.body_dim<p.body_dim:
        raise ValueError('rollback target is larger than the grown model')
    grown_cfg=dict(asdict(g),n_layers=p.n_layers,vocab_size=p.vocab_size,
                   ffn_hidden=p.ffn_hidden,body_dim=p.body_dim,
                   cond_extra_dim=p.cond_extra_dim)
    if grown_cfg!=asdict(p):
        raise ValueError('rollback may only undo depth, width, vocab and body growth')
    rolled=RawrphosLM(RawrphosConfig.from_dict(asdict(p)))
    ref=next(grown.parameters()); rolled=rolled.to(device=ref.device,dtype=ref.dtype)
    sd=grown.state_dict(); tgt=rolled.state_dict()
    for k in sd:
        if k in tgt: continue
        added_block=any(k.startswith(f'blocks.{i}.') for i in range(p.n_layers,g.n_layers))
        added_transition=k.startswith(f'blocks.{p.n_layers-1}.transition.')
        if not (added_block or added_transition):
            raise ValueError(f'rollback cannot drop unexpected tensor ({k})')
    old_hidden=_ffn_hidden(p)
    for k,v in tgt.items():
        if k not in sd: raise ValueError(f'rollback source is missing tensor ({k})')
        src=sd[k]
        if src.shape==v.shape:
            tgt[k]=src.clone()
        elif k=='token.weight' and src.shape[1:]==v.shape[1:]:
            tgt[k]=src[:p.vocab_size].clone()
        elif k.endswith('.ffn.0.weight') and src.shape[1:]==v.shape[1:]:
            tgt[k]=src[:old_hidden].clone()
        elif k.endswith('.ffn.0.bias'):
            tgt[k]=src[:old_hidden].clone()
        elif k.endswith('.ffn.2.weight') and src.shape[:1]==v.shape[:1]:
            tgt[k]=src[:,:old_hidden].clone()
        elif (k=='state_init42.weight' or k.endswith(('.transition.drive.weight',
                '.transition.m12_42.weight'))) and src.shape[1:]==v.shape[1:]:
            tgt[k]=src[:p.body_dim].clone()
        elif k in ('state_init42.bias',) or k.endswith(('.transition.drive.bias',
                '.transition.g42')):
            tgt[k]=src[:p.body_dim].clone()
        elif k.endswith('.transition.C.weight'):
            tgt[k]=src[:p.body_dim,:p.body_dim].clone()
        elif k.endswith('.transition.m42_12.weight') and src.shape[:1]==v.shape[:1]:
            tgt[k]=src[:,:p.body_dim].clone()
        elif k=='cond_gain':
            tgt[k]=src[:12+p.body_dim].clone()
        elif k=='cond_in.weight' and src.shape[:1]==v.shape[:1]:
            if p.cond_extra_dim:
                tgt[k]=torch.cat([src[:,:12+p.body_dim],src[:,src.shape[1]-p.cond_extra_dim:]],-1).clone()
            else:
                tgt[k]=src[:,:12+p.body_dim].clone()
        else:
            raise ValueError(f'unexpected rollback shape ({k})')
    rolled.load_state_dict(tgt)
    return rolled

# Default proof tolerance, same value as GROWTH_LOGIT_TOLERANCE in
# scripts/zeref_growth_rollback.py. Zero-init growth is function
# preserving in exact arithmetic; float32 reduction order changes with
# shape, so real-scale diffs measure 5.245208740234375e-06 here
# (run 50900712461, probe [[0,1,2,3]]) and 7.62939453125e-06 in the
# train-step proof (run 50896553717). The old 1e-6 default marked the
# grown model not function preserving and killed every candidate
# before training. Hash rollback stays exact; gate bars unchanged.
GROWTH_LOGIT_TOLERANCE=5e-5

def growth_rollback_receipt(parent,grown,input_ids=None,tol=GROWTH_LOGIT_TOLERANCE):
    """Hash-verified, function-preserving proof for one growth step.

    Rolls the grown model back to the parent config and checks the
    rolled checkpoint hash equals the parent hash exactly. When probe
    input is given, parent, grown (old vocab slice) and rolled logits
    must also agree. The receipt is data only; callers fail closed on
    a false hash_verified or function_preserving before training.
    """
    rolled=rollback_growth(grown,parent.config)
    parent_sha=checkpoint_sha256(parent)
    rolled_sha=checkpoint_sha256(rolled)
    receipt={
        'schema':'zeref-growth-rollback-receipt/v1',
        'parent_checkpoint_sha256':parent_sha,
        'grown_checkpoint_sha256':checkpoint_sha256(grown),
        'rolled_back_checkpoint_sha256':rolled_sha,
        'hash_verified':rolled_sha==parent_sha,
        'parent_parameters':parent.parameter_count(),
        'grown_parameters':grown.parameter_count(),
        'rolled_back_parameters':rolled.parameter_count(),
        'parent_config':parent.config.to_dict(),
        'grown_config':grown.config.to_dict(),
        'parent_body_dim':parent.config.body_dim,
        'grown_body_dim':grown.config.body_dim,
        'max_body_dim':None,
        'lifetime_ceiling':None,
        'new_body_slot_sources':body_slot_sources(
            parent.config.body_dim,grown.config.body_dim),
        'function_preserving':None,
        'max_abs_logit_diff':None,
        'logit_tolerance':tol,
    }
    if input_ids is not None:
        was_training=(parent.training,grown.training,rolled.training)
        parent.eval(); grown.eval(); rolled.eval()
        try:
            with torch.no_grad():
                parent_logits=parent(input_ids)['logits']
                grown_logits=grown(input_ids)['logits'][...,:parent.config.vocab_size]
                rolled_logits=rolled(input_ids)['logits']
        finally:
            parent.train(was_training[0]); grown.train(was_training[1])
            rolled.train(was_training[2])
        diff=max(float((parent_logits-grown_logits).abs().max()),
                 float((parent_logits-rolled_logits).abs().max()))
        receipt['max_abs_logit_diff']=diff
        receipt['function_preserving']=diff<=tol
    return receipt
