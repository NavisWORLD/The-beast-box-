"""CST Native Retention Consolidation Layer, Cory Shane Davis.

Training-time controller, not a new speech layer or a retrieval store.
Retain train-only source knowledge while restoring the parent distribution.
No checkpoint routing or inference changes; finite measured steps only.
"""
import copy
import math
import torch
from zeref_c139_interior import retract, finite_step, balance_loss

class RetentionConsolidationLayer:
    def __init__(self, params, optimizer, pack, restore, cap, origin, radius,
                 source_stats, anchor_stats, source_margin=.10):
        self.params=list(params)
        self.optimizer=optimizer
        self.pack=pack
        self.restore=restore
        self.cap=cap
        self.origin=origin
        self.radius=radius
        self.source_stats=source_stats
        self.anchor_stats=anchor_stats
        self.margin=float(source_margin)
        if not math.isfinite(self.margin) or self.margin<=0:
            raise ValueError("finite positive source margin required")
        with torch.no_grad():
            self.reference=source_stats().detach().double().clone()
        if self.reference.ndim!=1 or not self.reference.numel() or not torch.isfinite(self.reference).all():
            raise ValueError("finite source vector required")

    def step(self, objective):
        opt=self.optimizer
        before=self.pack(self.params)
        moments=copy.deepcopy(opt.state_dict())
        with torch.no_grad():
            mean0,max0=self.anchor_stats()
        score0=mean0+.25*max0
        accepted=False
        actual=0.
        checks=0
        projected=0
        scale=0.
        mean,maxrow=mean0,max0
        excess=0.
        try:
            opt.zero_grad(set_to_none=True)
            objective.backward()
            grad_norm=float(torch.nn.utils.clip_grad_norm_(self.params,1.,error_if_nonfinite=True))
            opt.step()
            proposal=self.cap(self.pack(self.params),self.origin,self.radius)
            self.restore(self.params,before)
            direction=proposal-before
            values=self.source_stats()
            delta=(values.detach().double()-self.reference).clamp_min(0)
            normals=[]
            # The verified interior step uses actual slope, rather than an
            # epsilon invisible after the minimum backtrack.  Activate only
            # sources close to their train-only support-loss ceiling.
            active=[i for i,v in enumerate(delta.tolist()) if v>=.7*self.margin]
            for n,i in enumerate(active):
                gs=torch.autograd.grad(values[i],self.params,retain_graph=n+1<len(active),allow_unused=True)
                normal=torch.cat([(torch.zeros_like(p) if g is None else g.detach()).flatten() for p,g in zip(self.params,gs)])
                normals.append((normal,self.margin,float(delta[i])))
            if normals:direction,projected=retract(direction,normals)
            for i in range(7):
                t=2.**(-i)
                candidate=self.cap(before+t*direction,self.origin,self.radius)
                self.restore(self.params,candidate)
                checks+=1
                with torch.no_grad():
                    candidate_delta=(self.source_stats().detach().double()-self.reference).clamp_min(0)
                    excess=float(candidate_delta.max())
                    mean,maxrow=self.anchor_stats()
                actual=float((self.pack(self.params)-before).norm())
                score=mean+.25*maxrow
                # Source loss constraint + monotone train-anchor repair.
                # No heldout score is consulted here; no terminal route.
                if finite_step(excess,excess,self.margin,self.margin) and math.isfinite(score) and score<score0-1e-10 and actual>1e-12:
                    accepted=True
                    scale=t
                    break
            if not accepted:
                self.restore(self.params,before)
                opt.load_state_dict(moments)
                actual=0.
                with torch.no_grad():
                    excess=float((self.source_stats().detach().double()-self.reference).clamp_min(0).max())
                    mean,maxrow=self.anchor_stats()
            return dict(accepted=accepted,scale=scale,checks=checks,projected=projected,
                        actual_delta_norm=actual,gradient_norm=grad_norm,source_max_excess=excess,
                        anchor_mean=mean,anchor_max=maxrow)
        except BaseException:
            self.restore(self.params,before)
            opt.load_state_dict(moments)
            raise
