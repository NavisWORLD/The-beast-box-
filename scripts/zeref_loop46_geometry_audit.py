"""Audit matched training-only geometry corrective versus capacity sidecar."""
import argparse
import json
import math
import random
import statistics
from pathlib import Path
from beastbox.zeref_loop46 import check, paired_p, margin_stats
from beastbox.zeref_loop46_generalize import audit_disjoint, TRAIN_FORMS, SCORED_FORMS
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine
from scripts.zeref_acquire46 import encode


def audit(checkpoint,directory,baseline):
    p=Path(directory);b=Path(baseline);s=json.loads((p/'summary.json').read_bytes());plan=json.loads((p/'plan.json').read_bytes())
    chain=Chain(p/'events.jsonl',head=s['head']);check(chain.count==s['rows'],'chain count');check((p/'plan.json').read_bytes()==(b/'plan.json').read_bytes(),'matched plan')
    rows=[json.loads(l)['event'] for l in (p/'events.jsonl').read_bytes().splitlines()]
    lock=rows[0];check(lock['pin']==PIN==s['pin'] and lock['plan_sha']==digest(canonical(plan)) and lock['train_only'] and lock['no_test_training_or_scoring'],'plan lock')
    disjoint=audit_disjoint(plan);e=engine(checkpoint)
    train={m['prompts'][f]:m['answer'] for p in plan['train'] for m in p['members'] for f in TRAIN_FORMS}
    dev={p['members'][p['taught']]['prompts']['statement']:p['members'][p['taught']]['answer'] for p in plan['dev']}
    steps=[r for r in rows if r['stage']=='train'];expected=lock['epochs']*8+lock['consolidation_updates']+lock['doses']*8
    base=[json.loads(l)['event'] for l in (b/'events.jsonl').read_bytes().splitlines()]
    matched=[r for r in base if r['stage']=='train' and r['arm']=='sidecar' and r['phase']!='challenge']
    check(len(steps)==len(matched)==expected,'matched step count')
    n=accepted=counterfactual=geometry_rows=0
    for i,(r,m) in enumerate(zip(steps,matched,strict=True)):
        check(r['step']==m['step']==i and all(r[k]==m[k] for k in ('phase','kind','prompts','forms','committed_writes')),'exact matched schedule')
        check(r['counterfactual_committed_writes']==r['persistent_writes']==0 and r['spectral_bound']<=.999999,'technical guard')
        tokens=0
        for prompt in r['prompts']:
            if r['kind']=='interference':
                j=int(prompt.split()[2]);check(prompt==f'What is {j} plus 19?' and 0<=j<20,'interference');answer=str(j+19)
            else:
                allowed=dev if r['phase']=='exposure' else train;check(prompt in allowed,'no query or reserved training');answer=allowed[prompt]
            tokens+=encode(e,prompt,answer)[0].numel()
        check(tokens==r['committed_writes']==r['logical_canonical_positions'],'canonical token count')
        if 'geometry_gap' in r:
            geometry_rows+=1;g=r['geometry_gap'];t=lock['geometry_temperature'];target=lock['geometry_target'];z=(target-g)/t
            softplus=max(z,0)+math.log1p(math.exp(-abs(z)))
            check(-2.000001<=g<=2.000001 and abs(t*softplus-r['geometry_loss'])<1e-6 and 0<=r['geometry_weight']<=lock['geometry_weight_max'],'bounded geometry loss')
            check(r['phase'] in ('acquire','consolidate') and r['geometry_weight']==r['alpha'],'training-only opened weight')
        n+=tokens;accepted+=r['accepted'];counterfactual+=r['counterfactual_forwards']
    def cluster_bootstrap(values):
        rng=random.Random(4629)
        estimates=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(50000))
        return [estimates[1250],estimates[48749]]
    result={}
    for f in SCORED_FORMS:
        score=[r for r in rows if r['stage']=='immediate' and r['form']==f]
        bs=[r for r in base if r['stage']=='immediate' and r['arm']=='sidecar' and r['form']==f]
        check(len(score)==len(bs)==16,'score count');paired={};basepair={}
        for group,flags in ((score,paired),(bs,basepair)):
            for r in group:
                pair=plan['dev'][r['pair']];m=next(m for m in pair['members'] if m['identity']==r['identity']);check(r['prompt']==m['prompts'][f] and r['taught']==(m==pair['members'][pair['taught']]),'score identity')
                check(r['reply_sha256']==digest(r['reply'].encode()) and r['match']==(r['reply'].strip()==m['answer']),'verbatim')
                check(sum(r['executed_hist'])==r['committed_writes'] and sum((i+1)*n for i,n in enumerate(r['executed_hist']))==r['executed_passes'] and r['counterfactual_committed_writes']==0,'executed write count')
                flags.setdefault(r['pair'],{})[r['taught']]=r['match']
        flags=[(paired[i][True],paired[i][False]) for i in range(8)];baseflags=[(basepair[i][True],basepair[i][False]) for i in range(8)]
        hit=sum(t for t,c in flags);check(s['exact'][f]==[hit,8],'summary exact')
        actual=next(r for r in rows if r['stage']=='immediate_teacher_forced' and r['form']==f);old=next(r for r in base if r['stage']=='immediate_teacher_forced' and r['arm']=='sidecar' and r['form']==f)
        result[f]=dict(corrective_taught=hit,corrective_control=sum(c for t,c in flags),corrective_p=paired_p(flags)[0],corrective_margin=margin_stats(actual['margins']),corrective_pair_cluster_bootstrap95=cluster_bootstrap(actual['margins']),baseline_taught=sum(t for t,c in baseflags),baseline_control=sum(c for t,c in baseflags),baseline_p=paired_p(baseflags)[0],baseline_margin=margin_stats(old['margins']),baseline_pair_cluster_bootstrap95=cluster_bootstrap(old['margins']),n=8)
    return dict(schema='loop46-geometry-corrective-audit/v1',pin=PIN,head=chain.head,rows=chain.count,accepted=accepted,train_rows=len(steps),geometry_rows=geometry_rows,logical_positions=n,counterfactual_forwards=counterfactual,counterfactual_committed_writes=0,verbatim_rows=48,dropped=0,disjoint=disjoint,matched_schedule=True,forms=result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');p.add_argument('baseline');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory,a.baseline),indent=2))
