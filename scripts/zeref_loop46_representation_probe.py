"""Inspect actual native prompt-only representation transfer, dev only, no optimization."""
import argparse
import json
from pathlib import Path
import torch
from torch.nn import functional as F
from scripts.zeref_loop46 import Chain, PIN, canonical, digest, engine, load_sidecar


def geometry(support,query):
    s,q=F.normalize(support,dim=-1),F.normalize(query,dim=-1)
    sim=q@s.T
    n=len(s);diag=sim.diag();off=sim[~torch.eye(n,dtype=torch.bool)].reshape(n,n-1)
    best=sim.argmax(-1);rank=(sim>diag[:,None]).sum(-1)+1
    return dict(n=n,nearest_identity_exact=int((best==torch.arange(n)).sum()),same_cosine=float(diag.mean()),other_cosine=float(off.mean()),mean_gap=float((diag-off.mean(-1)).mean()),ranks=rank.tolist(),matrix=sim.tolist())


def run(checkpoint,sidecar,sha,hosted_plan,out):
    torch.set_num_threads(1)
    e=engine(checkpoint);loop=load_sidecar(sidecar,sha)
    plan=json.loads(Path(hosted_plan).read_bytes());path=Path(out);path.mkdir(parents=True,exist_ok=False)
    chain=Chain(path/'events.jsonl');chain.append(dict(stage='locked',pin=PIN,sidecar_sha=sha,plan_sha=digest(canonical(plan)),split='dev',prompt_only=True,optimization=False,production_pin_changed=False))
    members=[m for p in plan['dev'] for m in p['members']]
    taught=torch.tensor([j==p['taught'] for p in plan['dev'] for j in range(2)])
    forms=('statement','original','alternate','paraphrase');reps={f:dict(base=[],loop=[],state=[]) for f in forms}
    with torch.no_grad():
        for f in forms:
            for m in members:
                ids=torch.tensor([e.tokenizer.encode('user: '+m['prompts'][f]+'\nassistant:',add_bos=True)])
                cap=[];c=torch.zeros(1,62)
                def boundary(h,s):
                    tape=loop(h,s,c,c.bool(),soft=False,fixed=2)
                    cap.append((h[0,-1].clone(),tape.h[0,-1].clone(),s[0,-1].clone()))
                    return tape.h,{'loop46':'diagnostic'}
                e.model(ids,condition54=c,loop46=boundary)
                h,l,s=cap[0]
                for name,v in zip(('base','loop','state'),(h,l,s)):
                    reps[f][name].append(v)
                chain.append(dict(stage='prompt',identity=m['identity'],form=f,prompt=m['prompts'][f],tokens=ids.numel(),base_sha=digest(h.numpy().tobytes()),loop_sha=digest(l.numpy().tobytes()),state_sha=digest(s.numpy().tobytes()),committed_writes=0))
    results={}
    for form in forms[1:]:
        results[form]={}
        for feature in ('base','loop','state'):
            a,b=torch.stack(reps['statement'][feature]),torch.stack(reps[form][feature]);results[form][feature]=dict(all=geometry(a,b),taught=geometry(a[taught],b[taught]),control=geometry(a[~taught],b[~taught]))
    chain.append(dict(stage='measure',results=results));summary=dict(pin=PIN,head=chain.head,rows=chain.count,results=results,production_pin_changed=False,no_claim_of_recollection=True)
    (path/'summary.json').write_bytes(canonical(summary));print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('sidecar');p.add_argument('sha');p.add_argument('hosted_plan');p.add_argument('output');a=p.parse_args();run(a.checkpoint,a.sidecar,a.sha,a.hosted_plan,a.output)
