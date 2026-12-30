"""Independent reader of native scale experiment journals. Fails closed on missing rows."""
import argparse, collections, hashlib, json, math, random
from pathlib import Path

def sha(b):return hashlib.sha256(b).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':')).encode()
def exact_p(pairs):
 b=sum(a and not c for a,c in pairs);c=sum(c and not a for a,c in pairs);n=b+c
 return min(1.0,2*sum(math.comb(n,i) for i in range(min(b,c)+1))/2**n) if n else 1.0
def ci(clusters,seed=73013):
 if not clusters:return None
 rng=random.Random(seed);n=len(clusters)
 means=sorted(sum(rng.choice(clusters) for _ in range(n))/n for _ in range(10000))
 return [means[249],means[9749]]
def audit(path,plan,acq,stages):
 rows=[];prior='0'*64
 for line in path.read_text().splitlines():
  row=json.loads(line); code=row.pop('entry_sha256')
  assert row['previous_sha256']==prior and sha(canonical(row))==code,(path,'chain')
  prior=code;rows.append(row)
 assert rows[0]['kind']=='start' and rows[-1]['kind']=='end',(path,'incomplete')
 assert rows[0]['plan_sha256']==sha((path.parent/f"plan-{plan['seed']}.json").read_bytes())
 assert {r['arm'] for r in rows}=={rows[0]['arm']} and {r['seed'] for r in rows}=={plan['seed']}
 assert rows[0]['params']==(49994832 if rows[0]['arm']=='grown' else 23635866)
 assert rows[-1]['updates']==acq+max(stages)
 updates=[r for r in rows if r['kind']=='update']
 assert len(updates)==acq+max(stages)
 assert [(r['phase'],r['i']) for r in updates]==[('acquire',i) for i in range(acq)]+[('interference',i) for i in range(1,max(stages)+1)]
 assert all(r['durable_writes']==0 and math.isfinite(r['loss']) and math.isfinite(r['gradient_norm']) for r in updates)
 assert sum(r['support_replay'] for r in updates)==acq+max(stages)//8
 rng=random.Random(plan['seed']); n=sum(plan['train_sources'].values())
 for r in updates:
  assert r['curriculum_indices']==[rng.randrange(n),rng.randrange(n)]
  if r['support_replay']:rng.randrange(4);rng.choice([0,1]);rng.choice([0,1])
 assert len(plan['taught'])==len(plan['controls'])==8
 assert not {x[0] for x in plan['taught']}&{x[0] for x in plan['controls']}
 assert not {x[1] for x in plan['taught']}&{x[1] for x in plan['controls']}
 assert not {q for q,a in plan['support']}&{q for q,a in plan['scored']}
 srows=[r for r in rows if r['kind']=='summary'];expected=['baseline','immediate']+[f'after_{x}' for x in stages]
 assert [r['stage'] for r in srows]==expected
 result=[]
 for s in srows:
  stage=s['stage']; b=[r for r in rows if r['kind']=='binding' and r['stage']==stage]; ins=[r for r in rows if r['kind']=='instruction' and r['stage']==stage]
  assert len(b)==48 and len(ins)==8 and len({(r['identity'],r['form']) for r in b})==48
  assert {(r['query'],r['target']) for r in b}=={tuple(r) for r in plan['scored']}
  for r in b+ins: assert r['exact']==(r['reply'].strip().casefold()==r['target'].casefold())
  lessons={q:a for q,a in plan['taught']};controls={q:a for q,a in plan['controls']}
  assert all((r['identity'] in lessons)==r['taught'] and (lessons|controls)[r['identity']]==r['target'] and r['durable_writes']==0 for r in b)
  by={(r['identity'],r['form']):r for r in b}
  margins=[]
  for i in range(0,8,2):
   pair=plan['taught'][i:i+2];margins.append(sum(by[(n,f)]['margin'] for n,_ in pair for f in range(3))/6)
  assert math.isclose(sum(margins)/len(margins),s['mean_margin'],abs_tol=1e-9)
  for f in range(3):
   assert s['taught'][f]==sum(by[(n,f)]['exact'] for n,_ in plan['taught'])
   assert s['controls'][f]==sum(by[(n,f)]['exact'] for n,_ in plan['controls'])
  assert s['instr_exact']==sum(r['exact'] for r in ins)
  ps=[exact_p([(by[(t[0],f)]['exact'],by[(c[0],f)]['exact']) for t,c in zip(plan['taught'],plan['controls'])]) for f in range(3)]
  result.append({**s,'paired_exact_p_per_form':ps,'pair_clustered_bootstrap_95_CI':ci(margins),'n_pair_clusters':len(margins)})
 return {'journal':path.name,'rows':len(rows),'last_entry_sha256':prior,'updates':len(updates),'support_replay_updates':sum(r['support_replay'] for r in updates),'draws':[r['curriculum_indices'] for r in updates],'summaries':result}

def run(directory,acq,stages):
 out=[]
 for planpath in sorted(directory.glob('plan-*.json')):
  p=json.loads(planpath.read_text());s=p['seed']
  a=audit(directory/f'{s}-base.jsonl',p,acq,stages);b=audit(directory/f'{s}-grown.jsonl',p,acq,stages)
  assert a['draws']==b['draws'],'unmatched optimizer draws'
  for arm in (a,b):
   arm.pop('draws')
   peak=arm['summaries'][1]['taught']
   for row in arm['summaries'][1:]:
    row['retention_relative_to_immediate']=[x/y if y else None for x,y in zip(row['taught'],peak)]
   out.append(arm)
 assert out
 return {'journal_count':len(out),'verified':True,'paired_draws_match':True,'no_discarded_rows':True,'results':out}
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('directory',type=Path);a.add_argument('--acq',type=int,default=64);a.add_argument('--stages',type=int,nargs='+',default=[64,320]);v=a.parse_args();print(json.dumps(run(v.directory,v.acq,v.stages),indent=2,sort_keys=True))
