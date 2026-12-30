"""Audit every continuation experiment row and paired improvement."""
import argparse,json
from pathlib import Path

def audit(root):
 p=Path(root);load=lambda prefix,seed:json.loads((p/f'{prefix}-{seed}.json').read_text());totals={};n=0
 for prefix,seeds in [('multiform',(223,227,229)),('shared-sequence',(313,317,331)),('phase',(347,349,353)),('temporal',(373,379,383))]:
  for seed in seeds:
   j=load(prefix,seed);raw=j['full_verbatim'];n+=len(raw)
   for r in raw:assert r['full_exact']==(r['reply_verbatim'].strip()==r['target'].strip())
   if prefix=='multiform':
    for arm,s in j['summary']['scores'].items():
     z=[r for r in j['first_tokens'] if r['arm']==arm];assert len(z)==s['n'] and sum(r['hit'] for r in z)==s['hits'];assert all(r['hit']==(r['first_token']==r['target']) for r in z)
    n+=len(j['first_tokens']);assert len(raw)==j['summary']['full_generation_count'] and sum(r['full_exact'] for r in raw)==j['summary']['full_exact']
   else:
    for arm,s in j['scores'].items():
     z=[r for r in raw if r['arm']==arm];assert len(z)==s['n'] and sum(r['full_exact'] for r in z)==s['full_exact'] and sum(r['first_correct'] for r in z)==s['first_correct'];totals[(prefix,arm)]=totals.get((prefix,arm),0)+s['full_exact']
 wins=losses=0
 for seed in (347,349,353):
  a=[r for r in load('phase',seed)['full_verbatim'] if r['arm']=='authentic'];b=load('prefill-only',seed)['full_verbatim'];assert [r['prompt'] for r in a]==[r['prompt'] for r in b];assert len(a)==len(b)==16;n+=len(b)
  wins+=sum(x['full_exact'] and not y['full_exact'] for x,y in zip(a,b));losses+=sum(y['full_exact'] and not x['full_exact'] for x,y in zip(a,b))
 assert wins==21 and losses==0;assert totals['phase','authentic']==22 and totals['temporal','authentic']==24;print('VERIFIED',n,'continuation rows; phase paired wins',wins,'losses',losses,'full exact across phase panels',46)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');audit(p.parse_args().directory)
