"""Independent fresh dev-only last-layer intent diagnostic audit."""
import argparse
import json
import random
import statistics
from pathlib import Path
from beastbox.zeref_loop46 import check,macs,paired_p
from scripts.zeref_loop46 import Chain,PIN,canonical,digest,engine
from scripts.zeref_acquire46 import encode
from scripts.zeref_loop46_intent_depth import normalized,mentions,answer_budget
from scripts.zeref_loop46_intent_capacity import plan


def ci(v,seed):
    r=random.Random(seed);s=sorted(statistics.mean(r.choices(v,k=len(v))) for _ in range(50000));return [s[1250],s[48749]]


def audit(checkpoint,directory,main_receipt):
    p=Path(directory);s=json.loads((p/'summary.json').read_bytes());m=json.loads((p/'plan.json').read_bytes());rows=[json.loads(l)['event'] for l in (p/'events.jsonl').read_bytes().splitlines()];j=Chain(p/'events.jsonl',head=s['head']);lock=rows[0];main=json.loads((Path(main_receipt)/'summary.json').read_bytes());check(j.count==s['rows'] and m==plan() and lock['plan_sha']==digest(canonical(m)),'fresh plan and journal')
    check(rows[1]['source_journal']==s['source_journal']==main['head'] and rows[1]['prior_exact']==main['arms']['intent']['generation']['exact'] and rows[1]['prior_exact']<14,'measured failure trigger')
    check(lock['fresh_dev_only'] and s['fresh_dev_only'] and not s['production_pin_changed'],'scope');e=engine(checkpoint);cap,lengths=answer_budget(e,m)
    # Tokenized complete labels and prompts disjoint, not just strings.
    for key in ('topic','answer','question','prompt'):
        a={tuple(e.tokenizer.encode(r[key])) for b in m['train'] for r in b};b={tuple(e.tokenizer.encode(r[key])) for q in m['dev'] for r in q};check(not a&b,'tokenized split overlap')
    training={a:[r for r in rows if r['stage']=='train' and r['arm']==a] for a in ('frozen','last_layer')};results={};exact_by_arm={}
    for arm,rs in training.items():
        check(len(rs)==lock['epochs']*len(m['train']),'matched steps');canon=accept=counter=0
        for i,r in enumerate(rs):
            check(r['step']==i and r['block']==training['frozen'][i]['block'] and r['epoch']==training['frozen'][i]['epoch'],'same initialization/order dose')
            b=m['train'][r['block']];check(r['prompts']==[q['prompt'] for q in b],'train only prompts');n=sum(encode(e,q['prompt'],q['answer'])[0].numel() for q in b);check(n==r['canonical_positions'] and r['counterfactual_committed_writes']==r['persistent_writes']==0 and r['counterfactual_forwards']==12 and r['bound']<=.999999,'write accounting');canon+=n;accept+=r['accepted'];counter+=r['counterfactual_forwards']
        score=[r for r in rows if r['stage']=='dev_generation' and r['arm']==arm];check(len(score)==20 and len({(r['block'],r['row']) for r in score})==20,'all dev scores');strict=[];norm=[];wi=wt=target=neither=0;hist=[0]*4
        for r in score:
            b=m['dev'][r['block']];i=r['row'];q=b[i];text=r['reply'];check(r['prompt']==q['prompt'] and r['reply_sha']==digest(text.encode()),'verbatim');strict.append(text.strip()==q['answer']);norm.append(normalized(text)==normalized(q['answer']));check(norm[-1]==r['exact'],'normalized exact');wi+=normalized(text)==normalized(b[i^1]['answer']);wt+=normalized(text)==normalized(b[i^2]['answer']);a=mentions(text,q['answer']);target+=a;neither+=not(a or mentions(text,b[i^1]['answer']) or mentions(text,b[i^2]['answer']));check(sum(r['hist'])==r['committed_writes'] and sum((j+1)*v for j,v in enumerate(r['hist']))==r['passes'] and r['counterfactual_committed_writes']==0,'actual native skip');hist=[a+b for a,b in zip(hist,r['hist'])]
        exact_by_arm[arm]=strict;mean=sum((i+1)*n for i,n in enumerate(hist))/sum(hist);tf=next(r for r in rows if r['stage']=='dev_teacher_forced' and r['arm']==arm);check(tf['nll']==s['arms'][arm]['teacher_forced']['nll'] and sum(norm)==s['arms'][arm]['generation']['exact'],'summary recomputation');changed=s['arms'][arm]['changed_last_tensors'];check(bool(changed)==(arm=='last_layer') and all(x.startswith('blocks.45.') for x in changed),'disposable native scope')
        results[arm]=dict(train_rows=len(rs),accepted=accept,canonical_positions=canon,counterfactual_forwards=counter,counterfactual_committed_writes=0,strict_exact=sum(strict),normalized_exact=sum(norm),wrong_intent_exact=wi,wrong_topic_exact=wt,target_mentioned=target,neither_mentioned=neither,n=20,teacher_nll=tf['nll'],intent_mean=tf['intent']['mean'],topic_mean=tf['topic']['mean'],intent_pair_cluster_bootstrap95=ci(tf['intent_margins'],lock['seed']),topic_pair_cluster_bootstrap95=ci(tf['topic_margins'],lock['seed']),hist=hist,mean_j=mean,loop_macs_per_token=macs(256,mean),changed_last_tensors=changed)
    results['last_layer']['paired_strict_vs_frozen']=paired_p(list(zip(exact_by_arm['last_layer'],exact_by_arm['frozen'])))
    return dict(schema='loop46-fresh-intent-capacity-audit/v1',pin=PIN,head=j.head,rows=j.count,verbatim_rows=40,dropped=0,tokenized_split_clean=True,fresh_dev_only=True,results=results)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');p.add_argument('main_receipt');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory,a.main_receipt),indent=2))
