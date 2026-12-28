"""Heldout combined-topic context diagnostic, no optimization or retuning."""
import argparse
import json
from pathlib import Path
import torch
from beastbox.zeref_loop46 import Loop46,check
from scripts.zeref_loop46 import Chain,PIN,canonical,digest,engine,load_sidecar
from scripts.zeref_loop46_intent_depth import plan,generate


def combined_test():
    blocks=[]
    for b in plan()['test']:
        context=b[0]['context']+' '+b[2]['context']
        blocks.append([dict(r,context=context,prompt=context+' '+r['question']+' Answer only what is asked.') for r in b])
    return blocks


def lock(out):
    path=Path(out);path.mkdir(parents=True,exist_ok=False);p=combined_test();(path/'plan.json').write_bytes(canonical(p));j=Chain(path/'events.jsonl')
    j.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(p)),source='combined original heldout contexts, exact original question/answer',optimization=False,threshold='reuse frozen single-topic dev calibration',arms=['bypass','adaptive','fixed2'],cap=24,production_pin_changed=False))
    return j.head


def run(checkpoint,main_receipt,out):
    torch.set_num_threads(2);path=Path(out);p=json.loads((path/'plan.json').read_bytes());line=json.loads((path/'events.jsonl').read_bytes().splitlines()[0]);j=Chain(path/'events.jsonl',head=line['sha']);check(j.count==1 and p==combined_test(),'locked test');m=Path(main_receipt);s=json.loads((m/'summary.json').read_bytes());check(s['pin']==PIN and not s['live_routing_earned'],'source pin');loop=load_sidecar(m/'halt_sidecar.pt',s['sidecar_sha']);e=engine(checkpoint);tau=next(r['tau'] for r in [json.loads(l)['event'] for l in (m/'events.jsonl').read_bytes().splitlines()] if r['stage']=='threshold' and r['arm']=='halt')
    j.append(dict(stage='source',sidecar_sha=s['sidecar_sha'],source_journal=s['head'],tau=tau,threshold_reused=True));results={}
    for arm,adapter,fixed,mode in [('bypass',Loop46(),None,'off'),('adaptive',loop,None,'live'),('fixed2',loop,2,'live')]:
        results[arm]=generate(e,adapter,p,tau,fixed,arm,'test_generation',j,24,mode=mode);print(arm,results[arm],flush=True)
    summary=dict(schema='loop46-combined-topic-distractor/v1',pin=PIN,source_journal=s['head'],sidecar_sha=s['sidecar_sha'],tau=tau,arms=results,production_pin_changed=False,head=j.head,rows=j.count)
    (path/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='mode',required=True);l=s.add_parser('lock');l.add_argument('out');r=s.add_parser('run');r.add_argument('checkpoint');r.add_argument('main_receipt');r.add_argument('out');a=p.parse_args()
    if a.mode=='lock':print(lock(a.out))
    else:run(a.checkpoint,a.main_receipt,a.out)
