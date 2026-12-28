"""Recompute representation geometry metrics from the hash-chained matrices."""
import argparse
import json
from pathlib import Path
from beastbox.zeref_loop46 import check
from scripts.zeref_loop46 import Chain, PIN, canonical, digest


def audit(directory,plan_file):
    path=Path(directory);plan=json.loads(Path(plan_file).read_bytes());summary=json.loads((path/'summary.json').read_bytes())
    chain=Chain(path/'events.jsonl',head=summary['head']);check(chain.count==summary['rows']==66,'journal count')
    rows=[json.loads(l)['event'] for l in (path/'events.jsonl').read_bytes().splitlines()];lock=rows[0]
    check(lock['pin']==summary['pin']==PIN and lock['plan_sha']==digest(canonical(plan)) and lock['prompt_only'] and not lock['optimization'],'source lock')
    members={m['identity']:m for p in plan['dev'] for m in p['members']};prompts=rows[1:-1];check(len(prompts)==64 and len({(r['identity'],r['form']) for r in prompts})==64,'prompt count')
    for r in prompts:
        check(r['prompt']==members[r['identity']]['prompts'][r['form']] and r['committed_writes']==0,'exact dev prompts')
    results=rows[-1]['results'];check(results==summary['results'],'matrix summary')
    for forms in results.values():
        for channels in forms.values():
            for m in channels.values():
                matrix=m['matrix'];n=m['n'];check(len(matrix)==n and all(len(r)==n for r in matrix),'matrix shape')
                diag=[matrix[i][i] for i in range(n)];off=[matrix[i][j] for i in range(n) for j in range(n) if i!=j];ranks=[1+sum(v>diag[i] for v in matrix[i]) for i in range(n)]
                nearest=sum(max(range(n),key=lambda j:matrix[i][j])==i for i in range(n));same=sum(diag)/n;other=sum(off)/len(off)
                check(nearest==m['nearest_identity_exact'] and ranks==m['ranks'] and abs(same-m['same_cosine'])<1e-6 and abs(other-m['other_cosine'])<1e-6 and abs(same-other-m['mean_gap'])<1e-6,'geometry recomputation')
    return dict(schema='loop46-representation-audit/v1',pin=PIN,head=chain.head,rows=chain.count,prompt_rows=64,dropped=0,prompt_only=True,no_training=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('plan');a=p.parse_args();print(json.dumps(audit(a.directory,a.plan),indent=2))
