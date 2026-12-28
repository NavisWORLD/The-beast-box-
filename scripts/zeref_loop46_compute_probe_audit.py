"""Recompute native compute probe receipts from the immutable journal."""
import argparse
import json
from pathlib import Path
from statistics import median
from beastbox.zeref_loop46 import macs, check
from beastbox.zeref_loop46_generalize import audit_disjoint
from scripts.zeref_loop46 import Chain, PIN, canonical, digest


def audit(directory):
    path=Path(directory);summary=json.loads((path/'summary.json').read_bytes());plan=json.loads((path/'plan.json').read_bytes())
    chain=Chain(path/'events.jsonl',head=summary['head']);check(chain.count==summary['rows']==51,'journal count')
    rows=[json.loads(line)['event'] for line in (path/'events.jsonl').read_bytes().splitlines()]
    locked,cal,forced=rows[:3]
    check(locked['pin']==PIN==summary['pin'] and locked['sidecar_sha']==summary['sidecar_sha'],'source')
    check(locked['plan_sha']==digest(canonical(plan)) and locked['cold_labels_are_negative_controls'],'locked plan')
    check(cal['holdout_touched'] is False and cal['tau']==summary['tau'],'dev threshold')
    disjoint=audit_disjoint(plan)
    for arm in ('adaptive','fixed2','fixed4'):
        gen=[r for r in rows[3:] if r['arm']==arm];check(len(gen)==16 and len({(r['pair'],r['member']) for r in gen})==16,'native row count')
        for r in gen:
            m=plan['test'][r['pair']]['members'][r['member']]
            check(r['prompt']==m['prompts']['original'] and r['reply_sha']==digest(r['reply'].encode()) and r['exact']==(r['reply'].strip()==m['answer']),'verbatim exact')
            check(sum(r['depth_histogram'])==r['committed_writes'] and sum((i+1)*n for i,n in enumerate(r['depth_histogram']))==r['executed_passes'] and r['counterfactual_committed_writes']==0,'executed writes')
            check(r['duration_ns']>0 and r['loop_cache_bytes']>0,'native runtime')
        hist=[sum(r['depth_histogram'][i] for r in gen) for i in range(4)];j=sum((i+1)*n for i,n in enumerate(hist))/sum(hist)
        a=summary['arms'][arm];check(a['hist']==hist and a['mean_j']==j and a['loop_macs_per_token']==macs(256,j),'executed compute')
        check(a['exact']==sum(r['exact'] for r in gen) and a['median_latency_ns']==median(r['duration_ns'] for r in gen) and a['median_loop_cache_bytes']==median(r['loop_cache_bytes'] for r in gen),'native summary')
        f=forced['results'][arm];h=f['hist'];depth=sum((i+1)*n for i,n in enumerate(h))/sum(h)
        check(depth==f['mean_passes'] and macs(256,depth)==f['macs_per_token'] and f==a['teacher_forced'],'teacher forced compute')
    check(summary['production_pin_changed'] is False,'pin unchanged')
    return dict(schema='loop46-native-compute-probe-audit/v1',head=chain.head,rows=chain.count,verbatim_rows=48,dropped=0,disjoint=disjoint,summary=summary)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory');print(json.dumps(audit(p.parse_args().directory),indent=2))
