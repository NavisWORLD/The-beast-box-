"""Independent replay of capacity diagnostic journal, including token counts."""
import argparse
import json
import random
import statistics
from pathlib import Path
from statistics import median
from beastbox.zeref_loop46 import check, macs, margin_stats, paired_p
from beastbox.zeref_loop46_generalize import audit_disjoint, TRAIN_FORMS, SCORED_FORMS
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine
from scripts.zeref_acquire46 import encode


def audit(checkpoint, directory):
    path=Path(directory)
    plan=json.loads((path/'plan.json').read_bytes())
    summary=json.loads((path/'summary.json').read_bytes())
    chain=Chain(path/'events.jsonl',head=summary['head'])
    check(chain.count==summary['rows'],'row count')
    events=[json.loads(l)['event'] for l in (path/'events.jsonl').read_bytes().splitlines()]
    lock=events[0]
    check(lock['stage']=='locked' and lock['plan_sha']==digest(canonical(plan)),'plan lock')
    check(lock['pin']==summary['pin']==PIN and summary['production_pin_changed'] is False,'pin')
    check(lock['test_pairs_reserved']==len(plan['test']) and summary['no_test_training_or_scoring'],'test reserve')
    disjoint=audit_disjoint(plan)
    e=engine(checkpoint)
    train={m['prompts'][f]:m['answer'] for p in plan['train'] for m in p['members'] for f in TRAIN_FORMS}
    support={p['members'][p['taught']]['prompts']['statement']:p['members'][p['taught']]['answer'] for p in plan['dev']}
    allowed={**train,**support}
    prohibited={m['identity'] for p in plan['test'] for m in p['members']}
    prohibited.update(m['identity'] for p in plan['dev'] for j,m in enumerate(p['members']) if j!=p['taught'])
    for split in plan.values():
        check(len({tuple(e.tokenizer.encode(m['identity'])) for p in split for m in p['members']})==2*len(split),'identity token collision')
    token_sets={split:{key:{tuple(e.tokenizer.encode(m[key])) for p in pairs for m in p['members']} for key in ('identity','answer')} for split,pairs in plan.items()}
    for split,pairs in plan.items():
        token_sets[split]['prompt']={tuple(e.tokenizer.encode(prompt)) for p in pairs for m in p['members'] for prompt in m['prompts'].values()}
    for x in token_sets:
        for y in token_sets:
            if x!=y:
                check(all(not(token_sets[x][k]&token_sets[y][k]) for k in ('identity','answer','prompt')),'token split collision')
    def grams(text):
        words=text.lower().split();return set(zip(words,words[1:],words[2:]))
    train_grams=set().union(*(grams(t) for t in TRAIN_FORMS.values()))
    template_overlap={f:len(grams(SCORED_FORMS[f])&train_grams) for f in ('alternate','paraphrase')}
    check(all(n==0 for n in template_overlap.values()),'heldout trigram template overlap')
    def cluster_bootstrap(values):
        rng=random.Random(4629)
        estimates=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(50000))
        return [estimates[1250],estimates[48749]]
    counts={}
    for arm in ('sidecar','last_layer'):
        rows=[r for r in events if r['stage']=='train' and r['arm']==arm]
        committed=counterfactual=accepted=0
        for i,r in enumerate(rows):
            check(r['step']==i,'optimizer step')
            check(r['counterfactual_committed_writes']==0 and r['persistent_writes']==0 and r['spectral_bound']<=.999999,'guard or write')
            n=0
            for prompt in r['prompts']:
                check(not any(identity in prompt for identity in prohibited),'forbidden identity')
                if r['kind']=='interference':
                    j=int(prompt.split()[2]);check(prompt==f'What is {j} plus 19?' and 0<=j<20,'interference');answer=str(j+19)
                else:
                    check(prompt in allowed,'unauthorized query');answer=allowed[prompt]
                    if r['phase']=='challenge':check(prompt in train,'challenge replay train only')
                n+=encode(e,prompt,answer)[0].numel()
            check(n==r['committed_writes']==r['logical_canonical_positions'],'canonical token count')
            committed+=n;counterfactual+=r['counterfactual_forwards'];accepted+=r['accepted']
        expected=lock['acquire_epochs']*8+lock['consolidation_updates']+lock['exposure_doses']*8+lock['challenge_unrelated_updates']+lock['challenge_replay_updates']
        check(len(rows)==expected,'optimizer count')
        stages={}
        for stage in ('immediate','delayed_64','delayed_320','delayed_640'):
            per_form={}
            for form in SCORED_FORMS:
                rr=[r for r in events if r['stage']==stage and r['arm']==arm and r['form']==form]
                check(len(rr)==16 and len({(r['pair'],r['identity']) for r in rr})==16,'scoring count')
                paired={}
                for r in rr:
                    pair=plan['dev'][r['pair']];member=next(m for m in pair['members'] if m['identity']==r['identity'])
                    check(r['prompt']==member['prompts'][form] and r['taught']==(member==pair['members'][pair['taught']]),'prompt or taught')
                    check(r['reply_sha256']==digest(r['reply'].encode()) and r['match']==(r['reply'].strip()==member['answer']),'verbatim exact')
                    check(r['counterfactual_committed_writes']==0 and sum(r['executed_hist'])==r['committed_writes'] and sum((j+1)*n for j,n in enumerate(r['executed_hist']))==r['executed_passes'],'native writes and passes')
                    check(r['answer_tokens']==len(e.tokenizer.encode(' '+member['answer'],add_eos=True))<r['generation_cap'],'token budget')
                    check(r['loop_cache_bytes']>0 and r['latency_ns']>0,'native metrics')
                    paired.setdefault(r['pair'],{})[r['taught']]=r['match']
                flags=[(paired[i][True],paired[i][False]) for i in range(8)]
                hit=sum(t for t,c in flags); control=sum(c for t,c in flags);p,w,l=paired_p(flags)
                expected_counts=summary['arms'][arm]['immediate'] if stage=='immediate' else summary['arms'][arm]['delayed'][stage.split('_')[-1]]['exact']
                check(expected_counts[form]==[hit,8],'summary exact')
                margins=[r for r in events if r['stage']==stage+'_teacher_forced' and r['arm']==arm and r['form']==form]
                check(len(margins)==1,'teacher-forced count')
                per_form[form]=dict(taught=hit,control=control,n=8,p=p,wins=w,losses=l,margin=margin_stats(margins[0]['margins']),pair_cluster_bootstrap95=cluster_bootstrap(margins[0]['margins']),teacher_forced_nll=margins[0]['nll'],median_latency_ns=median(r['latency_ns'] for r in rr),median_loop_cache_bytes=median(r['loop_cache_bytes'] for r in rr))
            stages[stage]=per_form
        compute=next(r for r in events if r['stage']=='compute' and r['arm']==arm)
        for name in ('adaptive','fixed2','fixed4'):
            row=compute[name];n=sum(row['hist']);j=sum((i+1)*m for i,m in enumerate(row['hist']))/n
            check(abs(j-row['mean_passes'])<1e-12 and abs(macs(256,j)-row['macs_per_token'])<1e-9,'executed compute recomputation')
        counts[arm]=dict(train_rows=len(rows),accepted=accepted,logical_positions=committed,counterfactual_forwards=counterfactual,counterfactual_committed_writes=0,stages=stages,compute=compute)
    return dict(schema='loop46-capacity-dev-audit/v1',pin=PIN,head=chain.head,rows=chain.count,dropped=0,disjoint=disjoint,tokenized_split_clean=True,heldout_template_trigram_intersection=template_overlap,verbatim_rows=384,arms=counts)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('directory');a=p.parse_args();print(json.dumps(audit(a.checkpoint,a.directory),indent=2))
