"""Train-only cross-form geometry corrective for measured native identity transfer failure.

Dev-only matched comparison to the sidecar capacity arm. No test query, identity
or answer participates. No architectural addition and no production routes.
"""
import argparse
import math
import random
from pathlib import Path
import torch
from torch.nn import functional as F
import scripts.zeref_generalize46 as gen
import scripts.zeref_loop46_capacity as cap
from beastbox.zeref_loop46 import beta, check, finite
from beastbox.zeref_loop46_generalize import form_margins, form_invariant_penalty, TRAIN_FORMS, SCORED_FORMS, guard_exposure
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine


def identity_geometry(left, right, temperature=.1, target=.25):
    """Bounded interaction of normalized same/different identity vectors.

    left/right are [2,d] and contain each identity at its causal first-answer
    boundary from two independent training forms. G in [-2,2]. For T>0,
    T*softplus((target-G)/T) lies in [0,target+2+T*ln(2)] for target>=0.
    Only training prompts reach this term. No answer tokens enter the feature.
    """
    check(left.shape==right.shape and left.ndim==2 and left.shape[0]==2,'pair geometry shape')
    check(math.isfinite(temperature) and temperature>0 and math.isfinite(target) and 0<=target<=2,'geometry coefficients')
    similarity=F.normalize(finite(left),dim=-1,eps=1e-8)@F.normalize(finite(right),dim=-1,eps=1e-8).T
    gap=(similarity[0,0]+similarity[1,1]-similarity[0,1]-similarity[1,0])/2
    penalty=temperature*F.softplus((target-gap)/temperature)
    return penalty,gap


def first_answer_boundary(tape,row):
    pos=(row.target[0]!=-100).nonzero()[0].item()
    return tape.h[0,pos]


class Trainer(cap.Trainer):
    def multi_form_step(self,pair,forms,cached,phase,kind='multi_form'):
        check(len(forms)==2,'two independently sampled forms')
        self.opt.zero_grad(set_to_none=True)
        ce_parts=[];hard_parts=[];expected_parts=[];margin_rows=[];geometry=[]
        committed=counterfactual=canonical_positions=0;prompts=[]
        for form in forms:
            rows=cached[form]
            soft=[cap.tail(self.e,self.loop,r,soft=True,fixed=self.fixed,commit=i<2) for i,r in enumerate(rows)]
            hard=[cap.tail(self.e,self.loop,r,soft=False,fixed=self.fixed) for r in rows[:2]]
            ce_parts.append(sum(x[0] for x in soft[:2])/sum(x[1] for x in soft[:2]))
            hard_parts.append(sum(x[0] for x in hard)/sum(x[1] for x in hard))
            expected_parts.append(torch.cat([x[2].expect().flatten() for x in soft[:2]]).mean())
            margin_rows.append(tuple(x[0] for x in soft))
            geometry.append(torch.stack([first_answer_boundary(x[2],r) for x,r in zip(soft[:2],rows[:2],strict=True)]))
            committed+=sum(x[4] for x in soft);canonical_positions+=sum(r.tokens for r in rows[:2]);counterfactual+=len(soft[2:])+len(hard)
            prompts += [m['prompts'][form] for m in pair['members']]
        ce=torch.stack(ce_parts).mean();hard_ce=torch.stack(hard_parts).mean();self._opening(ce)
        margins=form_margins(margin_rows);alpha=self._alpha();ponder=beta(self.step,self.dev_opened,maximum=.001,warm=16)
        geo,gap=identity_geometry(*geometry)
        # Bounded identity separation, opened with the existing binding warmup.
        weight=alpha
        total=ce+.5*hard_ce+alpha*form_invariant_penalty(margins)+ponder*torch.stack(expected_parts).mean()+weight*geo
        self.training_prompts+=prompts
        return self._apply(total,ce,hard_ce,margins,alpha,ponder,committed,counterfactual,
            dict(phase=phase,kind=kind,forms=list(forms),prompts=prompts,geometry_gap=float(gap.detach()),geometry_loss=float(geo.detach()),geometry_weight=weight),canonical_positions)


def run(checkpoint,out,seed=4629,epochs=12,doses=64):
    torch.set_num_threads(2);path=Path(out);path.mkdir(parents=True,exist_ok=False);journal=Chain(path/'events.jsonl')
    e=engine(checkpoint);plan=gen.design(seed,8,8,16);(path/'plan.json').write_bytes(canonical(plan))
    journal.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(plan)),seed=seed,epochs=epochs,doses=doses,
        matched_baseline='capacity sidecar',consolidation_updates=128,geometry_target=.25,geometry_temperature=.1,
        geometry_weight_max=4.,train_only=True,no_test_training_or_scoring=True,production_pin_changed=False))
    gen.cache_example=cap.cache_example;gen.tail=cap.tail
    train_cache=[{f:gen.pair_rows(e,p,f) for f in TRAIN_FORMS} for p in plan['train']]
    score_cache={(id(p),f):gen.pair_rows(e,p,f) for p in plan['dev'] for f in SCORED_FORMS}
    swaps=[m['answer'] for p in plan['train'] for m in p['members']]
    exposure=[(gen.exposure_rows(e,p,swaps[i*2]),swaps[i*2]) for i,p in enumerate(plan['dev'])]
    interference=[(cap.cache_example(e,f'What is {j} plus 19?',str(j+19)),f'What is {j} plus 19?') for j in range(20)]
    t=Trainer(e,seed,journal,'geometry',False);before=cap.hashes(e.model);rng=random.Random('capacity:'+str(seed));forms=list(TRAIN_FORMS)
    for epoch in range(epochs):
        order=list(range(8));rng.shuffle(order)
        for i in order:t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'acquire')
    for j in range(128):
        if j%4==3:
            i=rng.randrange(8);t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'consolidate','replay')
        else:
            r,p=interference[j%20];t.interference_step(r,p,'consolidate')
    for dose in range(doses):
        order=list(range(8));rng.shuffle(order)
        for i in order:
            rows,swap=exposure[i];t.exposure_step(plan['dev'][i],rows,swap)
    check(before==cap.hashes(e.model),'base changed')
    guard=guard_exposure(plan,t.training_prompts)
    gs=[score_cache[(id(p),'original')] for p in plan['dev']];tau,pred=cap.calibrate(e,t.loop,gs[:4]);t.tau=tau
    tokens={m['identity']:len(e.tokenizer.encode(' '+m['answer'],add_eos=True)) for p in plan['dev'] for m in p['members']};check(max(tokens.values())<12,'dev cap')
    exact,margins,flags=gen.score_forms(e,t.loop,plan['dev'],score_cache,tau,None,journal,'geometry','immediate',12,tokens)
    # Compare measured dev pair identity geometry using actual causal first-answer
    # representations from statement exposure and held-out forms; never optimize.
    geo={}
    with torch.no_grad():
        for form in SCORED_FORMS:
            values=[]
            for i,p in enumerate(plan['dev']):
                taught=p['taught'];r=exposure[i][0][0];x=first_answer_boundary(cap.tail(e,t.loop,r,soft=False,tau=tau)[2],r)
                group=score_cache[(id(p),form)];own,other=group[taught],group[1-taught]
                y=first_answer_boundary(cap.tail(e,t.loop,own,soft=False,tau=tau)[2],own)
                z=first_answer_boundary(cap.tail(e,t.loop,other,soft=False,tau=tau)[2],other)
                values.append(float(F.cosine_similarity(x,y,dim=0)-F.cosine_similarity(x,z,dim=0)))
            geo[form]=values
    summary=dict(schema='loop46-geometry-corrective-dev/v1',pin=PIN,seed=seed,exact=exact,margins=margins,flags=flags,dev_cosine_gaps=geo,
        guard=guard,tau=tau,dev_predicted_j=pred,production_pin_changed=False,no_test_training_or_scoring=True,head=journal.head,rows=journal.count)
    (path/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();run(a.checkpoint,a.output)
