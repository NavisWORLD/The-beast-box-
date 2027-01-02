"""C139 follow-up: old/new prompt-template matching, locked fresh query forms.
Prior approved-source heldouts are now development evidence, not a new blind panel.
This wrapper fixes a possible prompt-template shortcut; no production writes.
"""
import argparse, json, sys
from pathlib import Path
import zeref_c139_fact_retention_guard as run
import zeref_c139_approved_recall_guard as approved

FRESH=("In ordinary language, what does the term {name} refer to?",
       "If a learner encounters {name}, how would you explain it?")

def matched_plan(receipt, source, oracle):
    plan=approved.plan(receipt,source,oracle)
    denied=set(json.loads(oracle.read_bytes())["hashes"])
    for r in plan['wash']:
        r['support']=[run.frame('What does '+r['name']+' mean?')]+[run.frame(f.format(name=r['name'])) for f in approved.SUPPORT]
    for role,rows in plan.items():
        for r in rows:
            prior=set(r['queries'])
            fresh=[run.frame(f.format(name=r['name'])) for f in FRESH]
            assert not prior.intersection(fresh)
            # Report only newly locked forms as the validation panel.
            r['queries']=fresh
            if role!='control':
                for q in r['support']:
                    text=q.removeprefix('user: ').removesuffix('\nassistant:')
                    assert approved.sha(approved.normalize(text).encode()) not in denied
    allrows=sum(plan.values(),[])
    supports={approved.normalize(q) for r in allrows for q in r['support']}
    queries={approved.normalize(q) for r in allrows for q in r['queries']}
    assert not supports&queries
    return plan

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('out');p.add_argument('--receipt',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);a=p.parse_args()
    run.plan=lambda:matched_plan(a.receipt,a.source,a.oracle)
    sys.argv=[sys.argv[0],a.checkpoint,a.out,'--acquire','192','--interference','320']
    run.main()
