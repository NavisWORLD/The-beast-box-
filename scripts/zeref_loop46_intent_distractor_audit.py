"""Audit heldout combined-topic distractor replies with no score alteration."""
import argparse
import json
import statistics
from pathlib import Path
from beastbox.zeref_loop46 import check,macs
from scripts.zeref_loop46 import Chain,PIN,canonical,digest
from scripts.zeref_loop46_intent_depth import normalized,mentions
from scripts.zeref_loop46_intent_distractor import combined_test


def audit(directory,main_receipt):
    p=Path(directory);s=json.loads((p/'summary.json').read_bytes());plan=json.loads((p/'plan.json').read_bytes());rows=[json.loads(l)['event'] for l in (p/'events.jsonl').read_bytes().splitlines()];j=Chain(p/'events.jsonl',head=s['head']);m=json.loads((Path(main_receipt)/'summary.json').read_bytes());check(j.count==s['rows']==62 and plan==combined_test(),'locked combined plan')
    check(rows[0]['plan_sha']==digest(canonical(plan)) and rows[1]['sidecar_sha']==m['sidecar_sha']==s['sidecar_sha'] and rows[1]['source_journal']==m['head']==s['source_journal'],'source receipt')
    check(rows[1]['threshold_reused'] and s['pin']==PIN and not s['production_pin_changed'],'scope')
    results={}
    for arm in ('bypass','adaptive','fixed2'):
        rs=[r for r in rows if r['stage']=='test_generation' and r['arm']==arm];check(len(rs)==20 and len({(r['block'],r['row']) for r in rs})==20,'verbatim count');strict=norm=wi=wt=target=wrong_i=wrong_t=neither=0;hist=[0]*4
        for r in rs:
            b=plan[r['block']];i=r['row'];q=b[i];text=r['reply'];check(r['prompt']==q['prompt'] and r['reply_sha']==digest(text.encode()),'verbatim source');strict+=text.strip()==q['answer'];n=normalized(text)==normalized(q['answer']);check(n==r['exact'],'score');norm+=n
            wi+=normalized(text)==normalized(b[i^1]['answer']);wt+=normalized(text)==normalized(b[i^2]['answer']);a=mentions(text,q['answer']);bi=mentions(text,b[i^1]['answer']);bt=mentions(text,b[i^2]['answer']);target+=a;wrong_i+=bi;wrong_t+=bt;neither+=not(a or bi or bt);check(r['counterfactual_committed_writes']==0,'scoring writes');hist=[x+y for x,y in zip(hist,r['hist'])]
            if arm!='bypass':check(sum(r['hist'])==r['committed_writes'] and sum((i+1)*n for i,n in enumerate(r['hist']))==r['passes'] and r['loop_cache_bytes']>0,'actual native compute')
        mean=sum((i+1)*n for i,n in enumerate(hist))/sum(hist) if sum(hist) else 0.;check(norm==s['arms'][arm]['exact'],'summary exact');results[arm]=dict(n=20,strict_exact=strict,normalized_exact=norm,wrong_intent_exact=wi,wrong_topic_exact=wt,target_mentioned=target,wrong_intent_mentioned=wrong_i,wrong_topic_mentioned=wrong_t,neither_mentioned=neither,hist=hist,mean_j=mean,loop_macs_per_token=macs(256,mean) if arm!='bypass' else 0.,median_latency_ns=statistics.median(r['latency_ns'] for r in rs),median_loop_cache_bytes=statistics.median(r['loop_cache_bytes'] for r in rs))
    return dict(schema='loop46-combined-topic-audit/v1',pin=PIN,head=j.head,rows=j.count,verbatim_rows=60,dropped=0,results=results)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('main_receipt');a=p.parse_args();print(json.dumps(audit(a.directory,a.main_receipt),indent=2))
