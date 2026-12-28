"""Independent audit of native context-grounded intent/depth diagnostic."""
import argparse
import json
import random
import statistics
from pathlib import Path
import torch
from beastbox.zeref_loop46 import check,macs,paired_p,Route
from beastbox.zeref_loop46_intent import oracle_depth_targets
from scripts.zeref_acquire46 import encode
from scripts.zeref_loop46 import Chain,PIN,canonical,digest,engine,load_sidecar
from scripts.zeref_loop46_intent_depth import validate,normalized,mentions,answer_budget


def ci(values,seed):
    rng=random.Random(seed);v=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(50000));return [v[1250],v[48749]]


def audit(checkpoint,directory):
    path=Path(directory);plan=json.loads((path/'plan.json').read_bytes());summary=json.loads((path/'summary.json').read_bytes());chain=Chain(path/'events.jsonl',head=summary['head'])
    rows=[json.loads(l)['event'] for l in (path/'events.jsonl').read_bytes().splitlines()];lock=rows[0]
    check(chain.count==summary['rows'] and lock['stage']=='locked' and lock['plan_sha']==digest(canonical(plan)) and lock['pin']==summary['pin']==PIN,'source chain')
    check(summary['production_pin_changed'] is False and not summary['live_routing_earned'] and summary['decoder_unchanged'],'scope')
    validate(plan);e=engine(checkpoint);cap,lengths=answer_budget(e,plan);check(cap==lock['cap'] and lengths==lock['answer_tokens'],'canonical budget')
    token_sets={s:{k:{tuple(e.tokenizer.encode(r[k])) for b in blocks for r in b} for k in ('topic','prompt','answer','question')} for s,blocks in plan.items()}
    for x in token_sets:
        for y in token_sets:
            if x!=y:check(all(not(token_sets[x][k]&token_sets[y][k]) for k in ('topic','prompt','answer','question')),'tokenized split overlap')
    test_open=next(i for i,r in enumerate(rows) if r['stage']=='test_opened');check(all(r['stage'] not in ('train','train_oracle','halt_train','threshold') for r in rows[test_open+1:]),'test opened before all training and calibration complete')
    train={a:[r for r in rows if r['stage']=='train' and r['arm']==a] for a in ('ce','intent','fixed2')};counts={};expected=lock['epochs']*len(plan['train'])
    for arm,rs in train.items():
        check(len(rs)==expected,'train update count');n=accepted=counter=0
        for i,r in enumerate(rs):
            check(r['step']==i and r['block']==train['ce'][i]['block'] and r['epoch']==train['ce'][i]['epoch'],'matched schedule')
            block=plan['train'][r['block']];check(r['prompts']==[q['prompt'] for q in block],'train-only canonical prompts')
            tokens=sum(encode(e,q['prompt'],q['answer'])[0].numel() for q in block);check(tokens==r['canonical_positions'] and r['persistent_writes']==r['counterfactual_committed_writes']==0 and r['counterfactual_forwards']==12 and r['bound']<=.999999,'canonical writes and guard')
            if r['alpha']>0:check(arm!='ce' and r['core_opened'] is not None and i>r['core_opened'],'core opened before contrast')
            n+=tokens;accepted+=r['accepted'];counter+=r['counterfactual_forwards']
        counts[arm]=dict(train_rows=len(rs),accepted=accepted,canonical_positions=n,counterfactual_forwards=counter,counterfactual_committed_writes=0)
    oracle=[r for r in rows if r['stage']=='train_oracle'];check(len(oracle)==4*len(plan['train']),'oracle rows')
    by_diff={k:[0]*4 for k in ('easy','hard')}
    for r in oracle:
        item=plan['train'][r['block']][r['row']];check(item['difficulty']==r['difficulty'] and r['committed_writes']==r['counterfactual_committed_writes']==0,'oracle source');target=oracle_depth_targets(torch.tensor(r['loss_by_depth']),r['cost']).tolist();check(target==r['targets'] and len(target)==lengths[item['prompt']],'oracle depth recompute');h=by_diff[r['difficulty']]
        for t in target:h[t-1]+=1
    check(by_diff==summary['oracle_stats'],'oracle histogram')
    halt=[r for r in rows if r['stage']=='halt_train'];check(len(halt)==lock['halt_epochs']*len(oracle),'halt train rows')
    for i,r in enumerate(halt):check(r['step']==i and r['accepted'] and r['canonical_positions']==r['persistent_writes']==r['counterfactual_committed_writes']==0 and r['bound']<=.999999,'halt-only train')
    scope=next(r for r in rows if r['stage']=='halt_scope');check(set(scope['changed'])<= {'halt_w','halt_b'} and scope['changed'],'halt isolated')
    check(digest((path/'halt_sidecar.pt').read_bytes())==summary['sidecar_sha'],'sidecar bytes')
    candidate=load_sidecar(path/'halt_sidecar.pt',summary['sidecar_sha'])
    tau=next(r['tau'] for r in rows if r['stage']=='threshold' and r['arm']=='halt')
    with torch.no_grad():
        condition=torch.zeros(1,62);ids=torch.tensor([[1,5,7,11]])
        route=Route(e.model,candidate,condition,condition.bool(),'live',tau=tau)
        whole=route(ids,use_cache=True)
        split_route=Route(e.model,candidate,condition,condition.bool(),'live',tau=tau)
        first=split_route(ids[:,:3],use_cache=True);last=split_route(ids[:,3:],past_key_values=first['past_key_values'],use_cache=True)
        logit_delta=float((whole['logits'][:,-1]-last['logits'][:,-1]).abs().max())
        fast_delta=float((whole['past_key_values'][-1]['hebbian_fast']-last['past_key_values'][-1]['hebbian_fast']).abs().max())
        check(torch.allclose(whole['logits'][:,-1],last['logits'][:,-1],atol=1e-4,rtol=1e-4) and torch.allclose(whole['past_key_values'][-1]['hebbian_fast'],last['past_key_values'][-1]['hebbian_fast'],atol=1e-4,rtol=1e-4),'trained native prefix parity')
        check(route.committed_writes==split_route.committed_writes==4,'native parity write count')
    test={};all_exact={};verbatim=0
    for arm in ('bypass','ce','intent','fixed2','halt'):
        rs=[r for r in rows if r['stage']=='test_generation' and r['arm']==arm];nrows=4*len(plan['test']);check(len(rs)==nrows and len({(r['block'],r['row']) for r in rs})==nrows,'every score row')
        strict=[];norm=[];wrong_i=wrong_t=target_m=wi_m=wt_m=neither=0;hist=[0]*4;diff={k:dict(exact=0,normalized_exact=0,n=0,hist=[0]*4) for k in ('easy','hard')}
        for r in rs:
            b=plan['test'][r['block']];i=r['row'];q=b[i];reply=r['reply'];check(r['prompt']==q['prompt'] and r['topic']==q['topic'] and r['intent']==q['intent'] and r['difficulty']==q['difficulty'],'score plan identity')
            check(r['reply_sha']==digest(reply.encode()),'verbatim hash');verbatim+=1;strict.append(reply.strip()==q['answer']);norm.append(normalized(reply)==normalized(q['answer']))
            wi=b[i^1]['answer'];wt=b[i^2]['answer'];a=mentions(reply,q['answer']);bi=mentions(reply,wi);bt=mentions(reply,wt)
            check(r['exact']==norm[-1] and r['wrong_intent_exact']==(normalized(reply)==normalized(wi)) and r['wrong_topic_exact']==(normalized(reply)==normalized(wt)) and r['target_mentioned']==a and r['wrong_intent_mentioned']==bi and r['wrong_topic_mentioned']==bt,'exact and contrast mention recomputation')
            wrong_i+=r['wrong_intent_exact'];wrong_t+=r['wrong_topic_exact'];target_m+=a;wi_m+=bi;wt_m+=bt;neither+=not(a or bi or bt);check(r['counterfactual_committed_writes']==0 and r['latency_ns']>0,'scoring writes and latency')
            hist=[x+y for x,y in zip(hist,r['hist'])];d=diff[q['difficulty']];d['hist']=[x+y for x,y in zip(d['hist'],r['hist'])];d['exact']+=strict[-1];d['normalized_exact']+=norm[-1];d['n']+=1
            if arm!='bypass':check(sum(r['hist'])==r['committed_writes'] and sum((x+1)*v for x,v in enumerate(r['hist']))==r['passes'] and r['loop_cache_bytes']>0,'actual skip and cache')
        all_exact[arm]=strict
        for d in diff.values():d['mean_j']=sum((x+1)*v for x,v in enumerate(d['hist']))/sum(d['hist']) if sum(d['hist']) else 0.
        mean=sum((x+1)*v for x,v in enumerate(hist))/sum(hist) if sum(hist) else 0.
        g=summary['arms'][arm]['generation'];check(g['exact']==sum(norm) and g['wrong_intent_exact']==wrong_i and g['wrong_topic_exact']==wrong_t,'summary scores')
        test[arm]=dict(n=nrows,strict_exact=sum(strict),normalized_exact=sum(norm),wrong_intent_exact=wrong_i,wrong_topic_exact=wrong_t,target_mentioned=target_m,wrong_intent_mentioned=wi_m,wrong_topic_mentioned=wt_m,neither_mentioned=neither,hist=hist,mean_j=mean,loop_macs_per_token=macs(256,mean) if arm!='bypass' else 0.,median_latency_ns=statistics.median(r['latency_ns'] for r in rs),median_loop_cache_bytes=statistics.median(r['loop_cache_bytes'] for r in rs),difficulty=diff)
        if arm!='bypass':
            tf=next(r for r in rows if r['stage']=='test_teacher_forced' and r['arm']==arm);check(tf['nll']==summary['arms'][arm]['test']['nll'],'teacher forced summary');mean=sum((i+1)*n for i,n in enumerate(tf['hist']))/sum(tf['hist']);check(mean==tf['mean_passes'] and macs(256,mean)==tf['macs_per_token'],'teacher forced executed compute');test[arm]['teacher_forced']=dict(nll=tf['nll'],intent_mean=tf['intent']['mean'],topic_mean=tf['topic']['mean'],intent_pair_cluster_bootstrap95=ci(tf['intent_margins'],lock['seed']),topic_pair_cluster_bootstrap95=ci(tf['topic_margins'],lock['seed']),mean_j=mean,macs=tf['macs_per_token'],difficulty=tf['difficulty'])
    test['halt']['paired_strict_vs_ce']=paired_p(list(zip(all_exact['halt'],all_exact['ce'])))
    test['intent']['paired_strict_vs_ce']=paired_p(list(zip(all_exact['intent'],all_exact['ce'])))
    return dict(schema='loop46-context-intent-depth-audit/v1',pin=PIN,head=chain.head,rows=chain.count,verbatim_rows=verbatim,dropped=0,tokenized_split_clean=True,train=counts,halt_train_rows=len(halt),halt_oracle_rows=len(oracle),oracle_stats=by_diff,oracle_cost=summary['oracle_cost'],test=test,sidecar_sha=summary['sidecar_sha'],trained_prefix_parity=dict(logit_max_abs_delta=logit_delta,hebbian_fast_max_abs_delta=fast_delta,committed_positions_each=4),production_pin_changed=False)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory),indent=2))
