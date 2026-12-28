"""Dev-only native loop46 capacity diagnostic; no production checkpoint mutation.

Matched sidecar-only vs disposable final native block + sidecar. Statement-only
exposure, train-only form augmentation, no scored query optimization. The test
split is reserved and never cached, scored or trained by this diagnostic.
"""
import argparse
import copy
import math
import random
from dataclasses import dataclass
from pathlib import Path

import torch
from torch.nn import functional as F

import scripts.zeref_generalize46 as gen
from beastbox.zeref_loop46 import Loop46, Route, check, intervention, macs
from beastbox.zeref_loop46_generalize import TRAIN_FORMS, SCORED_FORMS, guard_exposure
from scripts.zeref_acquire46 import encode
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine

@dataclass
class Cached:
    h: torch.Tensor
    state: torch.Tensor
    target: torch.Tensor
    c: torch.Tensor
    mask: torch.Tensor
    tokens: int


def cache_example(e, prompt, answer):
    """Read exact native final-block input. No persistent write/cache."""
    ids, targets = encode(e, prompt, answer)
    captured = []
    def capture(_module, args):
        captured.append(tuple(x.detach().clone() for x in args[:2]))
    hook = e.model.blocks[-1].register_forward_pre_hook(capture)
    c = torch.zeros(1, 62)
    try:
        with torch.no_grad():
            e.model(ids, condition54=c)
    finally:
        hook.remove()
    check(len(captured) == 1, "exact last-layer input")
    return Cached(*captured[0], targets, c, c.bool(), ids.numel())


def tail(e, loop, row, *, soft, fixed=None, tau=0.75, variant="correct", commit=False):
    c, m = intervention(row.c, row.mask, variant)
    mask = torch.ones(row.h.shape[:2], dtype=torch.bool)
    h, s, _, _ = e.model.blocks[-1](row.h, row.state, mask)
    tape = loop(h, s, c, m, soft=soft, fixed=fixed, tau=tau)
    x, _, _ = e.model.hebbian(tape.h)
    logits = F.linear(e.model.norm(x), e.model.token.weight)
    n = int((row.target != -100).sum())
    loss = F.cross_entropy(logits.float().flatten(0, 1), row.target.flatten(), ignore_index=-100, reduction="sum")
    return loss, n, tape, logits, row.tokens if commit else 0


class Trainer(gen.Trainer):
    def __init__(self, e, seed, journal, arm, tune_last):
        super().__init__(e, seed, None, journal, arm)
        last = list(e.model.blocks[-1].parameters())
        for p in last:
            p.requires_grad_(tune_last)
        self.last = last if tune_last else []
        groups = [dict(params=[self.loop.w_out], lr=0.002),
                  dict(params=[p for name,p in self.loop.named_parameters() if name != "w_out"], lr=0.0001)]
        if self.last:
            groups.append(dict(params=self.last, lr=0.0003))
        self.opt = torch.optim.AdamW(groups, weight_decay=0.0)
        self.params = list(self.loop.parameters()) + self.last

    def _alpha(self):
        return 4 * super()._alpha()

    def _apply(self, total, ce, hard_ce, margins, alpha, ponder, committed, counterfactual, meta, canonical_positions):
        # Same envelope projection and accepted-update accounting as #1578,
        # with rollback of all unfrozen disposable tensors.
        total.backward()
        torch.nn.utils.clip_grad_norm_(self.params, 1.0, error_if_nonfinite=True)
        before = [p.detach().clone() for p in self.params]
        self.opt.step()
        accepted, projection = True, 1.0
        proposal = self.loop.bound()
        try:
            check(math.isfinite(proposal), "nonfinite recurrence proposal")
            if proposal > 0.95:
                projection = 0.95 / proposal
                with torch.no_grad():
                    self.loop.w_hh.copy_(projection * (torch.eye(self.loop.d) + self.loop.w_hh) - torch.eye(self.loop.d))
                    for name in ("w_hs", "w_sh", "w_ss"):
                        getattr(self.loop, name).mul_(projection)
            bound = self.loop.guard()
            check(all(torch.isfinite(p).all() for p in self.last), "nonfinite last layer")
        except ValueError:
            with torch.no_grad():
                for p, old in zip(self.params, before, strict=True):
                    p.copy_(old)
            self.opt.state.clear()
            accepted, projection, bound = False, 0.0, self.loop.guard()
        check(committed == canonical_positions and committed > 0, "canonical logical positions")
        self.journal.append(dict(stage="train", arm=self.arm, step=self.step,
            loss=float(total.detach()), ce=float(ce.detach()), hard_ce=float(hard_ce.detach()),
            margins=[float(x) for x in margins.detach()] if margins is not None else [],
            alpha=alpha, beta=ponder, accepted=accepted, spectral_bound=bound,
            proposal=proposal, projection=projection, committed_writes=committed,
            logical_canonical_positions=canonical_positions, persistent_writes=0,
            counterfactual_committed_writes=0, counterfactual_forwards=counterfactual,
            **meta))
        self.step += 1


def hashes(model):
    return {name:digest(p.detach().contiguous().numpy().tobytes()) for name,p in model.named_parameters()}


def calibrate(e, loop, groups, target=2.0):
    with torch.no_grad():
        cdf = torch.cat([tail(e, loop, r, soft=True)[2].p.cumsum(-1).reshape(-1,4)[:,:3]
                         for group in groups for r in group[:2]])
    return choose_tau(cdf, target)


def run(checkpoint, output, seed=4629, epochs=12, doses=64):
    torch.set_num_threads(2)
    path = Path(output)
    path.mkdir(parents=True, exist_ok=False)
    journal = Chain(path/'events.jsonl')
    plan = gen.design(seed, 8, 8, 16)
    (path/'plan.json').write_bytes(canonical(plan))
    journal.append(dict(stage='locked', schema='loop46-capacity-dev/v1', pin=PIN, seed=seed,
        plan_sha=digest(canonical(plan)), train_pairs=8, dev_pairs=8, test_pairs_reserved=16,
        acquire_epochs=epochs, exposure_doses=doses, consolidation_updates=128,
        challenge_unrelated_updates=640, challenge_replay_updates=160,
        dev_calibration_pairs=[0,1,2,3], dev_compute_probe_pairs=[4,5,6,7],
        optimizer='AdamW', loop_readout_lr=.002, loop_core_lr=.0001, last_layer_lr=.0003,
        alpha_max=4, target_depth=2.0, no_test_training_or_scoring=True,
        support_form='statement', generation_cap=12, production_pin_changed=False))
    gen.cache_example = cache_example
    gen.tail = tail
    result = {}
    for arm, tune in [('sidecar',False),('last_layer',True)]:
        e=engine(checkpoint)
        # Initial native block + loop replay must match cached execution.
        train_cache=[{f:gen.pair_rows(e,p,f) for f in TRAIN_FORMS} for p in plan['train']]
        score_cache={(id(p),f):gen.pair_rows(e,p,f) for p in plan['dev'] for f in SCORED_FORMS}
        swaps=[m['answer'] for p in plan['train'] for m in p['members']]
        exposure=[(gen.exposure_rows(e,p,swaps[i*2]),swaps[i*2]) for i,p in enumerate(plan['dev'])]
        interference=[(cache_example(e,f'What is {j} plus 19?',str(j+19)),f'What is {j} plus 19?') for j in range(20)]
        t=Trainer(e,seed,journal,arm,tune)
        p=plan['train'][0]['members'][0]
        ids,_=encode(e,p['prompts']['lesson'],p['answer'])
        with torch.no_grad():
            expected=e.model(ids,condition54=torch.zeros(1,62))['logits']
            got=tail(e,t.loop,train_cache[0]['lesson'][0],soft=False,fixed=2)[3]
        check(torch.equal(expected,got), 'cached native path must be bit-identical at zero loop readout')
        before=hashes(e.model)
        rng=random.Random('capacity:'+str(seed))
        forms=list(TRAIN_FORMS)
        for epoch in range(epochs):
            order=list(range(8)); rng.shuffle(order)
            for i in order:
                t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'acquire')
        for j in range(128):
            if j%4==3:
                i=rng.randrange(8)
                t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'consolidate','replay')
            else:
                r,p=interference[j%20]; t.interference_step(r,p,'consolidate')
        for dose in range(doses):
            order=list(range(8)); rng.shuffle(order)
            for i in order:
                rows,swap=exposure[i]; t.exposure_step(plan['dev'][i],rows,swap)
        guard=guard_exposure(plan,t.training_prompts)
        after=hashes(e.model)
        changed=[k for k in before if before[k]!=after[k]]
        check(all(k.startswith('blocks.45.') for k in changed), 'other base parameter changed')
        check(bool(changed)==tune,'capacity arm scope')
        gs=[score_cache[(id(p),'original')] for p in plan['dev']]
        tau,pred=calibrate(e,t.loop,gs[:4]); t.tau=tau
        a=gen.eval_groups(e,t.loop,gs[4:],tau,None)
        f2=gen.eval_groups(e,t.loop,gs[4:],tau,2)
        f4=gen.eval_groups(e,t.loop,gs[4:],tau,4)
        journal.append(dict(stage='compute',arm=arm,tau=tau,predicted=pred,adaptive=a,fixed2=f2,fixed4=f4,
                            same_weights=True,extra_macs_saved_vs_fixed4=1-a['macs_per_token']/f4['macs_per_token']))
        # score_forms uses native Route and Engine.complete; disjoint query templates.
        tokens={m['identity']:len(e.tokenizer.encode(' '+m['answer'],add_eos=True)) for p in plan['dev'] for m in p['members']}
        check(max(tokens.values())<12,'dev cap')
        immediate,margin,flags=gen.score_forms(e,t.loop,plan['dev'],score_cache,tau,None,journal,arm,'immediate',12,tokens)
        record=dict(immediate=immediate,margins=margin,flags=flags,compute=dict(adaptive=a,fixed2=f2,fixed4=f4),
                    changed_last_tensors=changed,training_guard=guard,delayed={})
        print(arm,'immediate',record['immediate'],'compute',a['mean_passes'],a['nll'],f2['nll'],f4['nll'],flush=True)
        rng=random.Random('capacity-challenge:'+str(seed))
        for j in range(640):
            r,p=interference[j%20];t.interference_step(r,p,'challenge')
            if j%4==3:
                i=rng.randrange(8)
                t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'challenge','replay')
            if j+1 in (64,320,640):
                late,lm,lf=gen.score_forms(e,t.loop,plan['dev'],score_cache,tau,None,journal,arm,f'delayed_{j+1}',12,tokens)
                record['delayed'][str(j+1)]=dict(exact=late,margins=lm,flags=lf)
                print(arm,'delayed',j+1,late,flush=True)
        record['training_guard']=guard_exposure(plan,t.training_prompts)
        result[arm]=record
    summary=dict(schema='loop46-capacity-dev/v1',pin=PIN,seed=seed,arms=result,no_test_training_or_scoring=True,
                 production_pin_changed=False,head=journal.head,rows=journal.count)
    (path/'summary.json').write_bytes(canonical(summary))
    print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');p.add_argument('--epochs',type=int,default=12);p.add_argument('--doses',type=int,default=64)
    a=p.parse_args();run(a.checkpoint,a.output,epochs=a.epochs,doses=a.doses)
