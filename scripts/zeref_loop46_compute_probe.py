"""Execute same-weight adaptive/fixed2/fixed4 native route benchmark on fresh cold labels."""
import argparse
import copy
import json
import statistics
import time
from pathlib import Path
import torch
from beastbox.zeref_loop46 import Route, macs, check
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_acquire46 import tail
from scripts.zeref_generalize46 import design, pair_rows, eval_groups
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine, load_sidecar


def run(checkpoint, sidecar, sha, directory):
    torch.set_num_threads(1)
    e=engine(checkpoint)
    loop=load_sidecar(sidecar,sha)
    path=Path(directory);path.mkdir(parents=True,exist_ok=False)
    chain=Chain(path/'events.jsonl')
    plan=design(4633,4,8,8)
    (path/'plan.json').write_bytes(canonical(plan))
    chain.append(dict(stage='locked',pin=PIN,sidecar_sha=sha,seed=4633,plan_sha=digest(canonical(plan)),
        calibration='dev original forms',probe='test original forms cold labels',fixed=[2,4],
        weights_same=True,production_pin_changed=False,temperature=0,generation_cap=12,
        cold_labels_are_negative_controls=True,cond62='ABSENT'))
    dev=[pair_rows(e,p,'original') for p in plan['dev']]
    test=[pair_rows(e,p,'original') for p in plan['test']]
    with torch.no_grad():
        cdf=torch.cat([tail(e,loop,r,soft=True)[2].p.cumsum(-1).reshape(-1,4)[:,:3] for group in dev for r in group[:2]])
    tau,pred=choose_tau(cdf,2.0)
    chain.append(dict(stage='calibration',tau=tau,pred=pred,dev_pairs=8,holdout_touched=False))
    variants=(('adaptive',None),('fixed2',2),('fixed4',4))
    forced={name:eval_groups(e,loop,test,tau,fixed) for name,fixed in variants}
    chain.append(dict(stage='teacher_forced',results=forced))
    results={name:[] for name,_ in variants}
    c=torch.zeros(1,62)
    # Rotate order per query to avoid systematic warm-cache bias.
    for i,p in enumerate(plan['test']):
        for j,m in enumerate(p['members']):
            idx=2*i+j
            for name,fixed in variants[idx%3:]+variants[:idx%3]:
                local=copy.copy(e); route=Route(e.model,loop,c,c.bool(),'live',fixed=fixed,tau=tau);local.model=route
                started=time.perf_counter_ns(); reply=local.complete('user: '+m['prompts']['original']+'\nassistant:',max_tokens=12,temperature=0,use_cache=True);duration=time.perf_counter_ns()-started
                row=dict(stage='native_generation',arm=name,pair=i,member=j,prompt=m['prompts']['original'],reply=reply,reply_sha=digest(reply.encode()),
                    exact=(reply.strip()==m['answer']),duration_ns=duration,loop_cache_bytes=route.peak_loop_cache_bytes,
                    depth_histogram=route.executed_histogram,committed_writes=route.committed_writes,executed_passes=route.total_passes,
                    counterfactual_committed_writes=0)
                check(sum(row['depth_histogram'])==row['committed_writes'] and sum((i+1)*n for i,n in enumerate(row['depth_histogram']))==row['executed_passes'],'native execution')
                chain.append(row);results[name].append(row)
    out={}
    for name,rows in results.items():
        hist=[sum(r['depth_histogram'][i] for r in rows) for i in range(4)]
        j=sum((i+1)*n for i,n in enumerate(hist))/sum(hist)
        out[name]=dict(generations=len(rows),exact=sum(r['exact'] for r in rows),hist=hist,mean_j=j,
                       loop_macs_per_token=macs(256,j),median_latency_ns=statistics.median(r['duration_ns'] for r in rows),
                       median_loop_cache_bytes=statistics.median(r['loop_cache_bytes'] for r in rows),teacher_forced=forced[name])
    summary=dict(pin=PIN,sidecar_sha=sha,tau=tau,dev_predicted_j=pred,arms=out,
        loop_macs_saving_vs_fixed4=1-out['adaptive']['loop_macs_per_token']/out['fixed4']['loop_macs_per_token'],
        production_pin_changed=False,head=chain.head,rows=chain.count)
    (path/'summary.json').write_bytes(canonical(summary));print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('sidecar');p.add_argument('sha');p.add_argument('directory');a=p.parse_args();run(a.checkpoint,a.sidecar,a.sha,a.directory)
