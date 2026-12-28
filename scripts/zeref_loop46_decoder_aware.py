"""Callable native decoder feasibility audit and fresh decoder-aware dev diagnostic.

Do not change the Engine defaults or old scored rows. Canonical tokenizer path
feasibility is not a claim that every alternative token path is impossible.
"""
import argparse
import json
import random
from pathlib import Path
import torch
import scripts.zeref_generalize46 as gen
import scripts.zeref_loop46_capacity as cap
import scripts.zeref_loop46_greedy_corrective as greedy
from beastbox.zeref_loop46 import check
from beastbox.zeref_loop46_generalize import TRAIN_FORMS, SCORED_FORMS, guard_exposure
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine


def banned_tokens(prefix,n):
    if n<=0 or len(prefix)<n-1:
        return set()
    stem=tuple(prefix[-(n-1):]) if n>1 else ()
    return {prefix[i+n-1] for i in range(len(prefix)-n+1) if tuple(prefix[i:i+n-1])==stem}


def canonical_feasibility(token_ids,no_repeat_ngram):
    blocked=[];repeated=[];prefix=[]
    for i,t in enumerate(token_ids):
        if t in banned_tokens(prefix,no_repeat_ngram):blocked.append(i)
        if t in prefix:repeated.append(i)
        prefix.append(t)
    return dict(tokens=list(token_ids),canonical_path_blocked_positions=blocked,repeated_token_positions=repeated,canonical_path_feasible=not blocked)


def audit_plan(e,plan):
    result={}
    for split,pairs in plan.items():
        rows=[]
        for i,p in enumerate(pairs):
            for k,m in enumerate(p['members']):
                ids=e.tokenizer.encode(' '+m['answer'],add_eos=True)
                rows.append(dict(pair=i,identity=m['identity'],taught=k==p['taught'],answer=m['answer'],**canonical_feasibility(ids,e.NO_REPEAT_NGRAM)))
        result[split]=dict(rows=rows,canonical_blocked=sum(not r['canonical_path_feasible'] for r in rows),repeated=sum(bool(r['repeated_token_positions']) for r in rows))
    return dict(pin=PIN,repetition_penalty=e.REPETITION_PENALTY,no_repeat_ngram=e.NO_REPEAT_NGRAM,tokenizer_vocab=e.tokenizer.vocab_size,model_vocab=e.model.config.vocab_size,split=result,alternative_token_paths_may_exist=True,old_scores_changed=False)


def correct_prefix_decoder_logits(logits,targets,rp=1.15,n=3,vocab_limit=None):
    """Mirror Engine.generate's decoding transforms at causal correct prefixes.

    For feasible canonical targets, the transformed correct-prefix argmax
    exactly describes the serving greedy trajectory up to its first wrong
    token, modulo native cached/uncached numeric parity and token decoding.
    """
    check(logits.shape[:2]==targets.shape and logits.shape[0]==1,'single row')
    valid=targets[0]!=-100;y=targets[0,valid].tolist();z=logits[0,valid];prefix=[];rows=[]
    check(canonical_feasibility(y,n)['canonical_path_feasible'],'canonical target banned by unchanged decoder')
    v=z.shape[-1];limit=v if vocab_limit is None else vocab_limit;check(0<limit<=v,'vocab limit')
    for i,t in enumerate(y):
        check(t<limit,'target outside tokenizer vocab');row=z[i];seen=torch.zeros(v,dtype=torch.bool,device=row.device)
        if prefix:seen[list(set(prefix))]=True
        row=torch.where(seen,torch.where(row>0,row/rp,row*rp),row)
        blocked=torch.arange(v,device=row.device)>=limit
        if banned_tokens(prefix,n):blocked[list(banned_tokens(prefix,n))]=True
        row=row.masked_fill(blocked,torch.finfo(row.dtype).min)
        rows.append(row);prefix.append(t)
    result=logits.clone();result[0,valid]=torch.stack(rows)
    return result


def run(checkpoint,out,initial_seed=4641,epochs=6,doses=24):
    torch.set_num_threads(2);path=Path(out);path.mkdir(parents=True,exist_ok=False);j=Chain(path/'events.jsonl')
    e=engine(checkpoint);attempts=[]
    for seed in range(initial_seed,initial_seed+100):
        plan=gen.design(seed,8,8,16);pre=audit_plan(e,plan);blocked={s:r['canonical_blocked'] for s,r in pre['split'].items()};attempts.append(dict(seed=seed,blocked=blocked))
        if not any(blocked.values()):break
    else:raise RuntimeError('no feasible canonical plan in prescribed seed range')
    (path/'plan.json').write_bytes(canonical(plan));(path/'feasibility.json').write_bytes(canonical(pre))
    j.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(plan)),feasibility_sha=digest(canonical(pre)),initial_seed=initial_seed,selected_seed=seed,preflight_seed_attempts=attempts,epochs=epochs,doses=doses,consolidation_updates=64,train_only=True,test_reserved=True,arms=['raw','decoder_aware'],decoder_unchanged=True,production_pin_changed=False))
    raw=greedy.greedy_prefix_penalty
    gen.cache_example=cap.cache_example;gen.tail=cap.tail
    results={}
    for arm in ('raw','decoder_aware'):
        e=engine(checkpoint)
        def aware(logits,targets,eos_id,**kw):
            adjusted=correct_prefix_decoder_logits(logits,targets,e.REPETITION_PENALTY,e.NO_REPEAT_NGRAM,e.tokenizer.vocab_size)
            return raw(adjusted,targets,eos_id,**kw)
        greedy.greedy_prefix_penalty=raw if arm=='raw' else aware
        train_cache=[{f:gen.pair_rows(e,p,f) for f in TRAIN_FORMS} for p in plan['train']];score_cache={(id(p),f):gen.pair_rows(e,p,f) for p in plan['dev'] for f in SCORED_FORMS};swaps=[m['answer'] for p in plan['train'] for m in p['members']];exposure=[(gen.exposure_rows(e,p,swaps[i*2]),swaps[i*2]) for i,p in enumerate(plan['dev'])];interference=[(cap.cache_example(e,f'What is {q} plus 19?',str(q+19)),f'What is {q} plus 19?') for q in range(20)]
        t=greedy.Trainer(e,seed,j,arm,True);before=cap.hashes(e.model);rng=random.Random('decoder-aware:'+str(seed));forms=list(TRAIN_FORMS)
        for epoch in range(epochs):
            order=list(range(8));rng.shuffle(order)
            for i in order:t.multi_form_step(plan['train'][i],rng.sample(forms,2),train_cache[i],'acquire')
        for q in range(64):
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
        exact,margins,flags=gen.score_forms(e,t.loop,plan['dev'],score_cache,tau,None,j,arm,'immediate',12,tokens)
        diagnostic={}
        with torch.no_grad():
            for form in SCORED_FORMS:
                diagnostic[form]=[]
                for i,p in enumerate(plan['dev']):
                    r=score_cache[(id(p),form)][p['taught']];out=cap.tail(e,t.loop,r,soft=False,tau=tau);_,diag=aware(out[3],r.target,e.tokenizer.eos_id)
                    diagnostic[form].append(diag);j.append(dict(stage='decoder_prefix_probe',arm=arm,form=form,pair=i,identity=p['members'][p['taught']]['identity'],committed_writes=0,**diag))
        results[arm]=dict(exact=exact,margins=margins,flags=flags,guard=guard,tau=tau,dev_predicted_j=pred,decoder_prefix_probe=diagnostic,changed_last_tensors=changed)
        print(arm,exact,flush=True)
    greedy.greedy_prefix_penalty=raw
    summary=dict(schema='loop46-decoder-aware-dev/v1',pin=PIN,seed=seed,arms=results,test_reserved=True,decoder_unchanged=True,production_pin_changed=False,head=j.head,rows=j.count)
    (path/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='mode',required=True);a=sub.add_parser('audit');a.add_argument('checkpoint');a.add_argument('plan');r=sub.add_parser('run');r.add_argument('checkpoint');r.add_argument('output');args=p.parse_args()
    if args.mode=='audit':print(json.dumps(audit_plan(engine(args.checkpoint),json.loads(Path(args.plan).read_bytes())),indent=2))
    else:run(args.checkpoint,args.output)
