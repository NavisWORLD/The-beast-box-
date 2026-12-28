"""Recompute fresh decoder-aware native diagnostic and matched schedules."""
import argparse
import json
import random
import statistics
from pathlib import Path
from beastbox.zeref_loop46 import check, margin_stats, paired_p
from beastbox.zeref_loop46_generalize import audit_disjoint, TRAIN_FORMS, SCORED_FORMS
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine
from scripts.zeref_acquire46 import encode
from scripts.zeref_generalize46 import design
from scripts.zeref_loop46_decoder_aware import audit_plan


def audit(checkpoint,directory):
    p=Path(directory);plan=json.loads((p/'plan.json').read_bytes());s=json.loads((p/'summary.json').read_bytes());feasibility=json.loads((p/'feasibility.json').read_bytes())
    chain=Chain(p/'events.jsonl',head=s['head']);check(chain.count==s['rows'],'row count');rows=[json.loads(l)['event'] for l in (p/'events.jsonl').read_bytes().splitlines()];lock=rows[0]
    check(lock['pin']==s['pin']==PIN and lock['plan_sha']==digest(canonical(plan)) and lock['feasibility_sha']==digest(canonical(feasibility)),'locked source');check(lock['test_reserved'] and s['test_reserved'] and lock['decoder_unchanged'] and s['decoder_unchanged'] and not s['production_pin_changed'],'scope')
    e=engine(checkpoint);disjoint=audit_disjoint(plan);check(audit_plan(e,plan)==feasibility,'feasibility exact recomputation')
    for attempt in lock['preflight_seed_attempts']:
        trial=design(attempt['seed'],8,8,16);a=audit_plan(e,trial);check(attempt['blocked']=={f:r['canonical_blocked'] for f,r in a['split'].items()},'preflight feasibility only')
    check(all(any(v['blocked'].values()) for v in lock['preflight_seed_attempts'][:-1]) and not any(lock['preflight_seed_attempts'][-1]['blocked'].values()) and plan==design(lock['selected_seed'],8,8,16),'first feasible preselected seed')
    train={m['prompts'][f]:m['answer'] for q in plan['train'] for m in q['members'] for f in TRAIN_FORMS};support={q['members'][q['taught']]['prompts']['statement']:q['members'][q['taught']]['answer'] for q in plan['dev']}
    steps={arm:[r for r in rows if r['stage']=='train' and r['arm']==arm] for arm in ('raw','decoder_aware')};expected=8*lock['epochs']+lock['consolidation_updates']+8*lock['doses'];check(all(len(v)==expected for v in steps.values()),'matched count')
    def ci(values):
        rng=random.Random(lock['selected_seed']);v=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(50000));return [v[1250],v[48749]]
    results={}
    for arm,events in steps.items():
        logical=accepted=counterfactual=greedy_rows=0
        for i,r in enumerate(events):
            check(r['step']==i and all(r[k]==steps['raw'][i][k] for k in ('phase','kind','forms','prompts','committed_writes')),'same prompt order and dose')
            check(r['counterfactual_committed_writes']==r['persistent_writes']==0 and r['spectral_bound']<=.999999,'guard')
            n=0
            for pmt in r['prompts']:
                if r['kind']=='interference':
                    q=int(pmt.split()[2]);check(pmt==f'What is {q} plus 19?' and 0<=q<20,'interference');a=str(q+19)
                else:
                    allowed=support if r['phase']=='exposure' else train;check(pmt in allowed,'no scored/test/control training');a=allowed[pmt]
                n+=encode(e,pmt,a)[0].numel()
            check(n==r['committed_writes']==r['logical_canonical_positions'],'canonical tokens')
            if 'greedy_loss' in r:
                greedy_rows+=1;check(0<=r['greedy_loss']<=10 and r['greedy_weight']==r['alpha'],'bounded loss')
                for q in r['greedy_hard_rows']:
                    k,N=q['prefix_exact_tokens'],q['target_tokens'];check(0<=k<=N and q['all_target_logits_rank_first']==(k==N) and q['premature_eos']==(k<N-1 and q['first_wrong_token']==e.tokenizer.eos_id),'prefix accounting')
            logical+=n;accepted+=r['accepted'];counterfactual+=r['counterfactual_forwards']
        forms={}
        for f in SCORED_FORMS:
            score=[r for r in rows if r['stage']=='immediate' and r['arm']==arm and r['form']==f];check(len(score)==16 and len({(r['pair'],r['identity']) for r in score})==16,'score count');paired={}
            for r in score:
                pair=plan['dev'][r['pair']];m=next(m for m in pair['members'] if m['identity']==r['identity']);check(r['prompt']==m['prompts'][f] and r['taught']==(m==pair['members'][pair['taught']]),'exact identity');check(r['reply_sha256']==digest(r['reply'].encode()) and r['match']==(r['reply'].strip()==m['answer']),'verbatim reply')
                check(sum(r['executed_hist'])==r['committed_writes'] and sum((i+1)*n for i,n in enumerate(r['executed_hist']))==r['executed_passes'] and r['counterfactual_committed_writes']==0,'executed writes');paired.setdefault(r['pair'],{})[r['taught']]=r['match']
            flags=[(paired[i][True],paired[i][False]) for i in range(8)];hit=sum(t for t,c in flags);check(s['arms'][arm]['exact'][f]==[hit,8],'summary exact')
            margin=next(r for r in rows if r['stage']=='immediate_teacher_forced' and r['arm']==arm and r['form']==f)
            probe=[r for r in rows if r['stage']=='decoder_prefix_probe' and r['arm']==arm and r['form']==f];check(len(probe)==8,'prefix probe rows')
            for r in probe:
                check(r['committed_writes']==0 and r['identity']==plan['dev'][r['pair']]['members'][plan['dev'][r['pair']]['taught']]['identity'],'read-only probe')
                k,N=r['prefix_exact_tokens'],r['target_tokens'];check(r['all_target_logits_rank_first']==(k==N) and r['premature_eos']==(k<N-1 and r['first_wrong_token']==e.tokenizer.eos_id),'decoder prefix')
            forms[f]=dict(taught=hit,control=sum(c for t,c in flags),n=8,p=paired_p(flags)[0],margin=margin_stats(margin['margins']),pair_cluster_bootstrap95=ci(margin['margins']),teacher_forced_nll=margin['nll'],mean_decoder_prefix_tokens=statistics.mean(r['prefix_exact_tokens'] for r in probe),premature_eos=sum(r['premature_eos'] for r in probe),all_decoder_targets_rank_first=sum(r['all_target_logits_rank_first'] for r in probe))
        results[arm]=dict(train_rows=len(events),accepted=accepted,logical_positions=logical,counterfactual_forwards=counterfactual,counterfactual_committed_writes=0,greedy_rows=greedy_rows,forms=forms)
    return dict(schema='loop46-decoder-aware-audit/v1',pin=PIN,head=chain.head,rows=chain.count,matched_schedule=True,verbatim_rows=96,decoder_prefix_probe_rows=48,dropped=0,disjoint=disjoint,seed=lock['selected_seed'],preflight_seed_attempts=lock['preflight_seed_attempts'],results=results)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory),indent=2))
