"""Audit matched first greedy-divergence corrective versus disposable last-layer capacity."""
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
    lock=rows[0];check(lock['pin']==PIN==s['pin'] and lock['plan_sha']==digest(canonical(plan)) and lock['train_only'] and lock['test_reserved'],'plan lock')
    disjoint=audit_disjoint(plan);e=engine(checkpoint)
    train={m['prompts'][f]:m['answer'] for p in plan['train'] for m in p['members'] for f in TRAIN_FORMS}
    dev={p['members'][p['taught']]['prompts']['statement']:p['members'][p['taught']]['answer'] for p in plan['dev']}
    steps=[r for r in rows if r['stage']=='train'];expected=lock['epochs']*8+lock['consolidation_updates']+lock['doses']*8
    base=[json.loads(l)['event'] for l in (b/'events.jsonl').read_bytes().splitlines()]
    matched=[r for r in base if r['stage']=='train' and r['arm']=='last_layer' and r['phase']!='challenge']
    check(len(steps)==len(matched)==expected,'matched step count')
    n=accepted=counterfactual=greedy_rows=0;first_failures=0;premature_eos=0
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
        if 'greedy_loss' in r:
            greedy_rows+=1
            check(0<=r['greedy_loss']<=lock['greedy_ceiling'] and r['greedy_weight']==r['alpha'] and 0<=r['greedy_weight']<=lock['greedy_weight_max'],'bounded opened greedy loss')
            check(r['phase'] in ('acquire','consolidate','exposure'),'no scored query training')
            for q in r['greedy_hard_rows']:
                k,N=q['prefix_exact_tokens'],q['target_tokens'];check(0<=k<=N and q['all_target_logits_rank_first']==(k==N),'first prefix failure')
                check(q['premature_eos']==(k<N-1 and q['first_wrong_token']==e.tokenizer.eos_id) and q['terminal_eos_wrong']==(k==N-1),'EOS count')
                check((q['minimum_gap']>0)==(k==N),'strict rank')
                first_failures+=k<N;premature_eos+=q['premature_eos']
        n+=tokens;accepted+=r['accepted'];counterfactual+=r['counterfactual_forwards']
    def cluster_bootstrap(values):
        rng=random.Random(4629)
        estimates=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(50000))
        return [estimates[1250],estimates[48749]]
    result={}
    for f in SCORED_FORMS:
        score=[r for r in rows if r['stage']=='immediate' and r['form']==f]
        bs=[r for r in base if r['stage']=='immediate' and r['arm']=='last_layer' and r['form']==f]
        check(len(score)==len(bs)==16,'score count');paired={};basepair={}
        for group,flags in ((score,paired),(bs,basepair)):
            for r in group:
                pair=plan['dev'][r['pair']];m=next(m for m in pair['members'] if m['identity']==r['identity']);check(r['prompt']==m['prompts'][f] and r['taught']==(m==pair['members'][pair['taught']]),'score identity')
                check(r['reply_sha256']==digest(r['reply'].encode()) and r['match']==(r['reply'].strip()==m['answer']),'verbatim')
                check(sum(r['executed_hist'])==r['committed_writes'] and sum((i+1)*n for i,n in enumerate(r['executed_hist']))==r['executed_passes'] and r['counterfactual_committed_writes']==0,'executed write count')
                flags.setdefault(r['pair'],{})[r['taught']]=r['match']
        flags=[(paired[i][True],paired[i][False]) for i in range(8)];baseflags=[(basepair[i][True],basepair[i][False]) for i in range(8)]
        hit=sum(t for t,c in flags);check(s['exact'][f]==[hit,8],'summary exact')
        actual=next(r for r in rows if r['stage']=='immediate_teacher_forced' and r['form']==f);old=next(r for r in base if r['stage']=='immediate_teacher_forced' and r['arm']=='last_layer' and r['form']==f)
        result[f]=dict(corrective_taught=hit,corrective_control=sum(c for t,c in flags),corrective_p=paired_p(flags)[0],corrective_margin=margin_stats(actual['margins']),corrective_pair_cluster_bootstrap95=cluster_bootstrap(actual['margins']),baseline_taught=sum(t for t,c in baseflags),baseline_control=sum(c for t,c in baseflags),baseline_p=paired_p(baseflags)[0],baseline_margin=margin_stats(old['margins']),baseline_pair_cluster_bootstrap95=cluster_bootstrap(old['margins']),n=8)
    prefix={}
    for f in SCORED_FORMS:
        probes=[q for q in rows if q['stage']=='dev_prefix_probe' and q['form']==f];check(len(probes)==8,'dev prefix probes')
        for q in probes:
            k,N=q['prefix_exact_tokens'],q['target_tokens'];check(q['committed_writes']==0 and q['premature_eos']==(k<N-1 and q['first_wrong_token']==e.tokenizer.eos_id) and (q['minimum_gap']>0)==(k==N),'dev read-only prefix receipt')
        prefix[f]=dict(mean_prefix_tokens=statistics.mean(q['prefix_exact_tokens'] for q in probes),all_rank_first=sum(q['all_target_logits_rank_first'] for q in probes),premature_eos=sum(q['premature_eos'] for q in probes))
    return dict(schema='loop46-greedy-corrective-audit/v1',pin=PIN,head=chain.head,rows=chain.count,accepted=accepted,train_rows=len(steps),greedy_rows=greedy_rows,training_first_failures=first_failures,training_premature_eos=premature_eos,logical_positions=n,counterfactual_forwards=counterfactual,counterfactual_committed_writes=0,verbatim_rows=48,dev_prefix_probe_rows=24,dropped=0,disjoint=disjoint,matched_schedule=True,dev_prefix_probe=prefix,forms=result)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');p.add_argument('baseline');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory,a.baseline),indent=2))
