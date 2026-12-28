"""Fresh bounded native last-layer intent capacity diagnostic.

Only after the frozen-sidecar intent result misses heldout transfer. Fresh
prelocked train/dev topics and forms, disposable last native block only.
No reserved test or old scored prompt optimized, no production routing.
"""
import argparse
import json
import math
import random
from pathlib import Path
import torch
from torch.nn import functional as F
import scripts.zeref_loop46_intent_depth as diag
from beastbox.zeref_loop46 import Loop46,check,intervention
from beastbox.zeref_loop46_intent import intent_penalty
from scripts.zeref_acquire46 import Cached,encode
from scripts.zeref_loop46 import Chain,PIN,canonical,digest,engine

DATA={
 'train':{
  'attribute':[('bicycle','orange','shed','pump'),('kettle','bronze','kitchen','towel')],
  'transfer':[('Sara','Yuri','pencil','curious'),('Evan','Tessa','map','helpful')],
  'quantity':[('carrots','turnips',8,5),('cups','plates',9,7)],
  'lexical':[('forest','a land area covered with trees','Birds lived in the forest.'),('valley','low land between hills','A river flowed through the valley.')],
  'relation':[('watch','box','cabinet'),('mouse','cage','room')],
 },
 'dev':{
  'attribute':[('drum','black','attic','sticks'),('chair','white','studio','cushion')],
  'transfer':[('Leo','June','sketch','friendly'),('Maya','Finn','poster','calm')],
  'quantity':[('roses','tulips',17,3),('pencils','erasers',19,5)],
  'lexical':[('island','land surrounded by water','A boat reached the island.'),('tunnel','a passage through or under something','The train entered the tunnel.')],
  'relation':[('ring','case','shelf'),('bird','nest','tree')],
 },
}
TEMPLATES={
 'train':{
  'attribute':('Color of the {0}: {1}. Garage note: its storage is the {2}; next to it are the {3}.','Identify the color recorded for {0}.','Identify the storage area of the object adjacent to {3}.'),
  'transfer':('A {2} was delivered by {0}, described as {3}, to {1}.','Name the person who delivered the {2}.','Name the person at the receiving end of the {3} deliverer.'),
  'quantity':('Counting record: {2} {0}; {3} {1}.','Read the direct {0} quantity.','Calculate the combined quantity on the record.'),
  'lexical':('Term {0} has this explanation: {1}. A usage reads: {2}','Supply the explanation of {0}.','Supply its usage, not the explanation.'),
  'relation':('The {0} was put into a {1}; that item was then put into a {2}.','Name the first layer containing {0}.','Name the second layer containing {0}.'),
 },
 'dev':{
  'attribute':('The {0} has the shade {1}, and the {3} is beside it in the {2}.','Which shade describes the {0}?','What is the location of the thing the {3} accompanies?'),
  'transfer':('{1} accepted a {2} from {0}, a {3} person.','From whom did the {2} come?','To whom did the {3} person transfer it?'),
  'quantity':('Stock ledger: {0} number {2}, whereas {1} number {3}.','Return the listed {0} quantity.','Return the sum of the listed quantities.'),
  'lexical':('In a glossary, {0} is described as {1}. Illustrative sentence: {2}','Provide the glossary description of {0}.','Provide only the illustrative sentence.'),
  'relation':('A {2} contains the {1} holding the {0}.','Identify the nearest container around {0}.','Identify the farthest container around {0}.'),
 }
}


def plan():
    result={}
    for split,families in DATA.items():
        blocks=[]
        for family,topics in families.items():
            block=[]
            for data in topics:
                temp=TEMPLATES[split][family];context=temp[0].format(*data)
                if family=='attribute':answers=(data[1],data[2]);intents=('color','location')
                elif family=='transfer':answers=(data[0],data[1]);intents=('sender','recipient')
                elif family=='quantity':answers=(str(data[2]),str(data[2]+data[3]));intents=('single_count','sum')
                elif family=='lexical':answers=(data[1],data[2]);intents=('definition','example')
                else:answers=(data[1],data[2]);intents=('direct_container','outer_container')
                for i in range(2):
                    question=temp[i+1].format(*data);block.append(dict(family=family,topic=str(data[0]),difficulty=('easy' if i==0 else 'hard'),intent=intents[i],context=context,question=question,prompt=context+' '+question+' Answer only what is asked.',answer=answers[i]))
            blocks.append(block)
        result[split]=blocks
    # Ensure no prior scored topic, prompt, answer, or question reused. Some
    # generic answer words may be common across human tasks but this plan
    # deliberately chooses distinct complete answer strings.
    old=diag.plan();new_rows=[r for blocks in result.values() for b in blocks for r in b];old_rows=[r for blocks in old.values() for b in blocks for r in b]
    for k in ('topic','prompt','answer','question'):
        check(not({r[k].lower() for r in new_rows}&{r[k].lower() for r in old_rows}),f'prior overlap {k}')
        check(not({r[k].lower() for b in result['train'] for r in b}&{r[k].lower() for b in result['dev'] for r in b}),f'split overlap {k}')
    return result


def lock(out,seed=4661,epochs=12):
    p=Path(out);p.mkdir(parents=True,exist_ok=False);m=plan();(p/'plan.json').write_bytes(canonical(m));j=Chain(p/'events.jsonl');return j.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(m)),seed=seed,epochs=epochs,arms=['frozen','last_layer'],fresh_dev_only=True,condition='prior frozen contrast heldout misses',production_pin_changed=False))


def cache_last(e,prompt,answer):
    ids,target=encode(e,prompt,answer);captured=[];c=torch.zeros(1,62)
    def hook(_module,args):captured.append(tuple(x.detach().clone() for x in args[:2]))
    h=e.model.blocks[-1].register_forward_pre_hook(hook)
    try:
        with torch.no_grad():e.model(ids,condition54=c)
    finally:h.remove()
    check(len(captured)==1,'native last-block input')
    return Cached(*captured[0],target,c,c.bool(),ids.numel())


def tail_last(e,loop,row,*,soft,fixed=None,tau=.75,variant='correct',commit=False):
    c,m=intervention(row.c,row.mask,variant);mask=torch.ones(row.h.shape[:2],dtype=torch.bool);h,s,_,_=e.model.blocks[-1](row.h,row.state,mask)
    tape=loop(h,s,c,m,soft=soft,fixed=fixed,tau=tau);x,_,_=e.model.hebbian(tape.h);logits=F.linear(e.model.norm(x),e.model.token.weight);n=int((row.target!=-100).sum());loss=F.cross_entropy(logits.float().flatten(0,1),row.target.flatten(),ignore_index=-100,reduction='sum')
    return loss,n,tape,logits,row.tokens if commit else 0


def hashes(model):return {n:digest(p.detach().contiguous().numpy().tobytes()) for n,p in model.named_parameters()}


def fit(e,cache,train,seed,epochs,arm,tune,j):
    torch.manual_seed(seed);loop=Loop46();last=list(e.model.blocks[-1].parameters()) if tune else []
    for p in last:p.requires_grad_(True)
    groups=[dict(params=[loop.w_out],lr=.002),dict(params=[p for n,p in loop.named_parameters() if n!='w_out'],lr=.0001)]
    if last:groups.append(dict(params=last,lr=.0003))
    opt=torch.optim.AdamW(groups,weight_decay=0.);params=list(loop.parameters())+last;rng=random.Random(seed);step=0;opened=None
    for epoch in range(epochs):
        order=list(range(len(train)));rng.shuffle(order)
        for k in order:
            own,wi,wt=cache[k];opt.zero_grad(set_to_none=True)
            soft=[tail_last(e,loop,r,soft=True,commit=True) for r in own];si=[tail_last(e,loop,r,soft=True) for r in wi];st=[tail_last(e,loop,r,soft=True) for r in wt];hard=[tail_last(e,loop,r,soft=False) for r in own]
            ce=sum(x[0] for x in soft)/sum(x[1] for x in soft);hc=sum(x[0] for x in hard)/sum(x[1] for x in hard)
            core=[p for n,p in loop.named_parameters() if n not in ('w_out','halt_w','halt_b')];grads=torch.autograd.grad(ce,core,retain_graph=True,allow_unused=True);gn=math.sqrt(sum(float(g.detach().double().square().sum()) for g in grads if g is not None))
            if opened is None and float(loop.w_out.detach().norm())>1e-8 and gn>1e-10:opened=step
            alpha=0. if opened is None else 4.*min(1.,(step-opened)/16);penalty,mi,mt=intent_penalty(torch.stack([x[0] for x in soft]),torch.stack([x[0] for x in si]),torch.stack([x[0] for x in st]));loss=ce+.5*hc+alpha*penalty
            loss.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);before=[p.detach().clone() for p in params];opt.step();proposal=loop.bound();accepted=True;projection=1.
            try:
                check(math.isfinite(proposal),'bound')
                if proposal>.95:
                    projection=.95/proposal
                    with torch.no_grad():
                        eye=torch.eye(loop.d);loop.w_hh.copy_(projection*(eye+loop.w_hh)-eye)
                        for key in ('w_hs','w_sh','w_ss'):getattr(loop,key).mul_(projection)
                bound=loop.guard();check(all(torch.isfinite(p).all() for p in last),'last layer finite')
            except ValueError:
                with torch.no_grad():
                    for p,v in zip(params,before,strict=True):p.copy_(v)
                opt.state.clear();accepted=False;projection=0.;bound=loop.guard()
            committed=sum(r[4] for r in soft);check(committed==sum(r.tokens for r in own) and sum(r[4] for r in si+st+hard)==0,'write accounting')
            j.append(dict(stage='train',arm=arm,step=step,epoch=epoch,block=k,alpha=alpha,core_opened=opened,ce=float(ce.detach()),hard_ce=float(hc.detach()),intent_margin=float(mi.detach()),topic_margin=float(mt.detach()),accepted=accepted,projection=projection,bound=bound,canonical_positions=committed,persistent_writes=0,counterfactual_forwards=12,counterfactual_committed_writes=0,prompts=[r['prompt'] for r in train[k]]));step+=1
    return loop


def run(checkpoint,main_receipt,out):
    torch.set_num_threads(2);p=Path(out);m=json.loads((p/'plan.json').read_bytes());first=json.loads((p/'events.jsonl').read_bytes().splitlines()[0]);j=Chain(p/'events.jsonl',head=first['sha']);check(j.count==1 and m==plan(),'prelocked fresh plan');lock=first['event'];prior=json.loads((Path(main_receipt)/'summary.json').read_bytes());check(prior['arms']['intent']['generation']['exact']<.7*20,'only after measured holdout failure')
    j.append(dict(stage='trigger',source_journal=prior['head'],prior_exact=prior['arms']['intent']['generation']['exact'],train_only=True));diag.cache_example=cache_last;diag.tail=tail_last;results={}
    for arm,tune in [('frozen',False),('last_layer',True)]:
        e=engine(checkpoint);cap,lengths=diag.answer_budget(e,m);train=[diag.prepare(e,b) for b in m['train']];dev=[diag.prepare(e,b) for b in m['dev']];q=m['train'][0][0];ids,_=encode(e,q['prompt'],q['answer'])
        with torch.no_grad():
            expected=e.model(ids,condition54=torch.zeros(1,62))['logits'];got=tail_last(e,Loop46(),train[0][0][0],soft=False,fixed=2)[3];check(torch.equal(expected,got),'exact frozen native last-block cache')
        before=hashes(e.model);loop=fit(e,train,m['train'],lock['seed'],lock['epochs'],arm,tune,j);after=hashes(e.model);changed=[k for k in before if before[k]!=after[k]];check(bool(changed)==tune and all(k.startswith('blocks.45.') for k in changed),'disposable last block only')
        tau,pred=diag.calibrate(e,loop,dev);teacher=diag.evaluate(e,loop,dev,m['dev'],tau,None,j,arm,'dev_teacher_forced');generation=diag.generate(e,loop,m['dev'],tau,None,arm,'dev_generation',j,cap);results[arm]=dict(teacher_forced=teacher,generation=generation,changed_last_tensors=changed,tau=tau,dev_predicted_j=pred);print(arm,teacher['nll'],generation,flush=True)
    summary=dict(schema='loop46-fresh-intent-capacity/v1',pin=PIN,source_journal=prior['head'],arms=results,production_pin_changed=False,fresh_dev_only=True,head=j.head,rows=j.count);(p/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();s=p.add_subparsers(dest='mode',required=True);l=s.add_parser('lock');l.add_argument('out');r=s.add_parser('run');r.add_argument('checkpoint');r.add_argument('main_receipt');r.add_argument('out');a=p.parse_args()
    if a.mode=='lock':print(lock(a.out))
    else:run(a.checkpoint,a.main_receipt,a.out)
