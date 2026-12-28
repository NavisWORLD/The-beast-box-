"""Train-only first greedy-divergence correction inside native loop46.

Matched disposable last-layer capacity diagnostic; no scored-query optimization.
A causal correct-prefix forward includes the exact free-running prefix until
its first wrong argmax. Penalize that earliest wrong competitor and all target
positions, including EOS, without changing inference or exact scoring.
"""
import argparse
import math
import random
from pathlib import Path
import torch
from torch.nn import functional as F
import scripts.zeref_generalize46 as gen
import scripts.zeref_loop46_capacity as cap
from beastbox.zeref_loop46 import LN9, beta, check, finite
from beastbox.zeref_loop46_generalize import form_margins, form_invariant_penalty, TRAIN_FORMS, SCORED_FORMS, guard_exposure
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine


def greedy_prefix_penalty(logits,targets,eos_id,temperature=.5,target=.25,ceiling=10.):
    """Bounded mean and first-divergence margin, all vocabulary competitors.

    m_i = logit(correct_i)-max(logit(other_i)). If every m_i>0, deterministic
    greedy follows the correct sequence including EOS, by causal induction.
    T*softplus((target-m)/T) is compressed by ceiling*tanh(x/ceiling).
    Each term is in [0,ceiling]; no reward for premature EOS or a longer reply.
    First error index is detached, and masked prompt positions are excluded.
    """
    check(logits.shape[:2]==targets.shape and logits.ndim==3 and logits.shape[0]==1,'single canonical row')
    check(temperature>0 and ceiling>0 and target>=0 and all(math.isfinite(x) for x in (temperature,ceiling,target)),'coefficients')
    z=finite(logits[targets!=-100]);y=targets[targets!=-100]
    check(len(y)>0 and int(y[-1])==eos_id,'target must end in EOS')
    own=z.gather(-1,y[:,None]).squeeze(-1)
    wrong=z.scatter(-1,y[:,None],float('-inf'));other,competitor=wrong.max(-1)
    gap=own-other
    penalty=ceiling*torch.tanh(temperature*F.softplus((target-gap)/temperature)/ceiling)
    bad=(gap.detach()<=0).nonzero().flatten();first=int(bad[0]) if len(bad) else len(y)
    focus=penalty[first] if first<len(y) else penalty.new_zeros(())
    summary=dict(target_tokens=len(y),prefix_exact_tokens=first,first_wrong_token=int(competitor[first]) if first<len(y) else None,
                 premature_eos=bool(first<len(y)-1 and int(competitor[first])==eos_id),terminal_eos_wrong=bool(first==len(y)-1),
                 all_target_logits_rank_first=first==len(y),minimum_gap=float(gap.detach().min()))
    return .5*(penalty.mean()+focus),summary


class Trainer(cap.Trainer):
    def multi_form_step(self,pair,forms,cached,phase,kind='multi_form'):
        check(len(forms)==2,'two forms');self.opt.zero_grad(set_to_none=True)
        ce_parts=[];hard_parts=[];expected_parts=[];margin_rows=[];greedy=[];greedy_rows=[]
        committed=counterfactual=canonical_positions=0;prompts=[]
        for form in forms:
            rows=cached[form]
            soft=[cap.tail(self.e,self.loop,r,soft=True,fixed=self.fixed,commit=i<2) for i,r in enumerate(rows)]
            hard=[cap.tail(self.e,self.loop,r,soft=False,fixed=self.fixed) for r in rows[:2]]
            ce_parts.append(sum(x[0] for x in soft[:2])/sum(x[1] for x in soft[:2]));hard_parts.append(sum(x[0] for x in hard)/sum(x[1] for x in hard))
            expected_parts.append(torch.cat([x[2].expect().flatten() for x in soft[:2]]).mean());margin_rows.append(tuple(x[0] for x in soft))
            for x,r in zip(hard,rows[:2],strict=True):
                v,receipt=greedy_prefix_penalty(x[3],r.target,self.e.tokenizer.eos_id);greedy.append(v);greedy_rows.append(receipt)
            for x,r in zip(soft[:2],rows[:2],strict=True):greedy.append(greedy_prefix_penalty(x[3],r.target,self.e.tokenizer.eos_id)[0])
            committed+=sum(x[4] for x in soft);canonical_positions+=sum(r.tokens for r in rows[:2]);counterfactual+=len(soft[2:])+len(hard)
            prompts += [m['prompts'][form] for m in pair['members']]
        ce=torch.stack(ce_parts).mean();hard_ce=torch.stack(hard_parts).mean();self._opening(ce)
        margins=form_margins(margin_rows);alpha=self._alpha();ponder=beta(self.step,self.dev_opened,maximum=.001,warm=16)
        greedy_loss=torch.stack(greedy).mean();total=ce+.5*hard_ce+alpha*form_invariant_penalty(margins)+ponder*torch.stack(expected_parts).mean()+alpha*greedy_loss
        self.training_prompts+=prompts
        return self._apply(total,ce,hard_ce,margins,alpha,ponder,committed,counterfactual,
            dict(phase=phase,kind=kind,forms=list(forms),prompts=prompts,greedy_loss=float(greedy_loss.detach()),greedy_weight=alpha,greedy_hard_rows=greedy_rows),canonical_positions)

    def exposure_step(self,pair,rows,swap_answer):
        taught=pair['members'][pair['taught']];prompt=taught['prompts']['statement'];self.opt.zero_grad(set_to_none=True)
        own=cap.tail(self.e,self.loop,rows[0],soft=True,fixed=self.fixed,commit=True);swap=cap.tail(self.e,self.loop,rows[1],soft=True,fixed=self.fixed);hard=cap.tail(self.e,self.loop,rows[0],soft=False,fixed=self.fixed)
        ce,hard_ce=own[0]/own[1],hard[0]/hard[1];self._opening(ce);margin=(swap[0]-own[0]).reshape(1);alpha=self._alpha();ponder=beta(self.step,self.dev_opened,maximum=.001,warm=16)
        penalty=.5*F.softplus((LN9-margin)/.5).mean();g1,_=greedy_prefix_penalty(own[3],rows[0].target,self.e.tokenizer.eos_id);g2,receipt=greedy_prefix_penalty(hard[3],rows[0].target,self.e.tokenizer.eos_id);g=(g1+g2)/2
        total=ce+.5*hard_ce+alpha*penalty+ponder*own[2].expect().mean()+alpha*g;self.training_prompts.append(prompt)
        return self._apply(total,ce,hard_ce,margin,alpha,ponder,own[4],2,
            dict(phase='exposure',kind='statement_only',forms=['statement'],prompts=[prompt],taught_identity=taught['identity'],swap_answer_source='train_pool',greedy_loss=float(g.detach()),greedy_weight=alpha,greedy_hard_rows=[receipt]),rows[0].tokens)


def run(checkpoint,out,seed=4629,epochs=12,doses=64):
    torch.set_num_threads(2);path=Path(out);path.mkdir(parents=True,exist_ok=False);j=Chain(path/'events.jsonl');e=engine(checkpoint);plan=gen.design(seed,8,8,16);(path/'plan.json').write_bytes(canonical(plan))
    j.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(plan)),seed=seed,epochs=epochs,doses=doses,matched_baseline='capacity last_layer',consolidation_updates=128,greedy_target=.25,greedy_temperature=.5,greedy_ceiling=10.,greedy_weight_max=4.,train_only=True,statement_only_dev=True,test_reserved=True,production_pin_changed=False))
    gen.cache_example=cap.cache_example;gen.tail=cap.tail
    train_cache=[{f:gen.pair_rows(e,p,f) for f in TRAIN_FORMS} for p in plan['train']];score_cache={(id(p),f):gen.pair_rows(e,p,f) for p in plan['dev'] for f in SCORED_FORMS};swaps=[m['answer'] for p in plan['train'] for m in p['members']];exposure=[(gen.exposure_rows(e,p,swaps[i*2]),swaps[i*2]) for i,p in enumerate(plan['dev'])];interference=[(cap.cache_example(e,f'What is {q} plus 19?',str(q+19)),f'What is {q} plus 19?') for q in range(20)]
    t=Trainer(e,seed,j,'greedy',True);before=cap.hashes(e.model);rng=random.Random('capacity:'+str(seed));forms=list(TRAIN_FORMS)
    for epoch in range(epochs):
        order=list(range(8));rng.shuffle(order)
        for i in order:t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'acquire')
    for q in range(128):
        if q%4==3:
            i=rng.randrange(8);t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'consolidate','replay')
        else:
            r,p=interference[q%20];t.interference_step(r,p,'consolidate')
    for dose in range(doses):
        order=list(range(8));rng.shuffle(order)
        for i in order:
            rows,swap=exposure[i];t.exposure_step(plan['dev'][i],rows,swap)
    after=cap.hashes(e.model);changed=[k for k in before if before[k]!=after[k]];check(bool(changed) and all(k.startswith('blocks.45.') for k in changed),'disposable scope')
    guard=guard_exposure(plan,t.training_prompts);gs=[score_cache[(id(p),'original')] for p in plan['dev']];tau,pred=cap.calibrate(e,t.loop,gs[:4]);t.tau=tau
    tokens={m['identity']:len(e.tokenizer.encode(' '+m['answer'],add_eos=True)) for p in plan['dev'] for m in p['members']};check(max(tokens.values())<12,'generation cap')
    exact,margins,flags=gen.score_forms(e,t.loop,plan['dev'],score_cache,tau,None,j,'greedy','immediate',12,tokens)
    diagnostic={}
    with torch.no_grad():
        for form in SCORED_FORMS:
            diagnostic[form]=[]
            for i,p in enumerate(plan['dev']):
                r=score_cache[(id(p),form)][p['taught']];out=cap.tail(e,t.loop,r,soft=False,tau=tau);_,diag=greedy_prefix_penalty(out[3],r.target,e.tokenizer.eos_id)
                diagnostic[form].append(diag);j.append(dict(stage='dev_prefix_probe',form=form,pair=i,identity=p['members'][p['taught']]['identity'],committed_writes=0,**diag))
    summary=dict(schema='loop46-greedy-corrective-dev/v1',pin=PIN,seed=seed,exact=exact,margins=margins,flags=flags,guard=guard,tau=tau,dev_predicted_j=pred,changed_last_tensors=changed,dev_prefix_probe=diagnostic,production_pin_changed=False,test_reserved=True,head=j.head,rows=j.count)
    (path/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();run(a.checkpoint,a.output)
