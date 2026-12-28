"""Native cycle125 context-grounded intent/topic contrast and depth diagnostic.

No random identity memorization, scored training, live routing, checkpoint
mutation, or decoder modification. Context facts and requested answer types
are paired; topic and intent negatives are train-only symmetric swaps.
"""
import argparse
import copy
import json
import math
import random
import re
import time
from pathlib import Path
import torch
from torch.nn import functional as F
from beastbox.zeref_loop46 import Loop46,Route,check,macs,margin_stats
from beastbox.zeref_loop46_intent import DEPTHS,contrast_margins,intent_penalty,oracle_depth_targets,halt_supervision
from scripts.zeref_acquire46 import cache_example,tail
from scripts.zeref_acquire46_calibrate import choose_tau
from scripts.zeref_loop46 import Chain,PIN,canonical,digest,engine,preflight,save_sidecar

# Five families, two topics per split. Each context has direct and more
# involved requests. Gold answers are ordinary facts present in the prompt.
DATA={
 'train':{
  'attribute':[('canoe','blue','boathouse','compass'),('lantern','amber','workshop','gloves')],
  'transfer':[('Mira','Lena','scarf','tall'),('Omar','Nina','notebook','quiet')],
  'quantity':[('apples','pears',4,3),('shells','stones',6,5)],
  'lexical':[('harbor','a sheltered place for boats','A ship entered the harbor.'),('meadow','an open field of grass','The deer crossed the meadow.')],
  'relation':[('rabbit','basket','cabin'),('button','pouch','drawer')],
 },
 'dev':{
  'attribute':[('scooter','green','garage','helmet'),('vase','purple','cupboard','ribbon')],
  'transfer':[('Iris','Felix','envelope','young'),('Dora','Hugo','parcel','patient')],
  'quantity':[('plums','cherries',12,3),('marbles','beads',14,4)],
  'lexical':[('orchard','land planted with fruit trees','The farmer walked through the orchard.'),('glacier','a large moving mass of ice','The glacier moved slowly.')],
  'relation':[('coin','wallet','desk'),('puppy','crate','porch')],
 },
 'test':{
  'attribute':[('wagon','yellow','barn','rope'),('bottle','silver','pantry','cloth')],
  'transfer':[('Ada','Eli','ticket','kind'),('Rosa','Noah','package','brave')],
  'quantity':[('oranges','lemons',21,5),('buttons','pins',23,7)],
  'lexical':[('desert','a dry region with little rain','Camels crossed the desert.'),('library','a place for borrowing books','I visited the library.')],
  'relation':[('key','tin','closet'),('kitten','carrier','hall')],
 }
}
# Entire query templates differ by split, test not optimized or calibrated.
TEMPLATES={
 'train':{
  'attribute':('The {0} is {1}. It stays inside a {2}. A {3} rests next to the {0}.','What color is the {0}?','Where is the thing beside the {3} kept?'),
  'transfer':('{0} gave a {2} to {1}. The giver was {3}.','Who gave the {2}?','Who received the gift from the {3} person?'),
  'quantity':('There are {2} {0} and {3} {1} in a box.','How many {0} are there?','How many items are there in total?'),
  'lexical':('Word: {0}. Meaning: {1}. Example: {2}','Define {0}.','Give the example sentence for {0}.'),
  'relation':('The {0} is inside a {1}. The {1} is inside the {2}.','What directly contains the {0}?','What is the outermost container of the {0}?'),
 },
 'dev':{
  'attribute':('A {1} {0} is stored in the {2}; the {3} lies beside it.','Name the hue of the {0}.','Which storage location holds the object next to the {3}?'),
  'transfer':('The {3} {0} handed a {2} over to {1}.','Identify the sender of the {2}.','Which person got that item from its {3} sender?'),
  'quantity':('A bag holds {2} {0} along with {3} {1}.','Give just the number of {0}.','Count everything in that bag.'),
  'lexical':('Vocabulary note: {0} means {1}. Sample usage: {2}','State the meaning of this vocabulary word, {0}.','Repeat the sample usage rather than its meaning.'),
  'relation':('A {1} holds the {0}, and the {2} holds that {1}.','Name the immediate holder of the {0}.','Name the final outer holder reached from the {0}.'),
 },
 'test':{
  'attribute':('Beside a {3} sits a {0} colored {1}; its home is the {2}.','Tell me the {0} color.','In which place does the neighbor of the {3} belong?'),
  'transfer':('A {2} passed from {0}, who was {3}, into the hands of {1}.','Which individual sent the {2}?','Name the recipient of the item sent by the {3} individual.'),
  'quantity':('The inventory lists {2} {0} plus {3} {1}.','Report the {0} count only.','Add both inventory counts and report the sum.'),
  'lexical':('For {0}, the definition reads: {1}. A sentence is recorded: {2}','What does the term {0} refer to?','Quote the recorded sentence, not the definition.'),
  'relation':('Inside the {2} sits a {1}, which contains the {0}.','Which object encloses the {0} first?','Where is the {0} ultimately contained?'),
 }
}


def plan():
    result={}
    for split,families in DATA.items():
        blocks=[]
        for family,topics in families.items():
            block=[]
            for data in topics:
                template= TEMPLATES[split][family]
                context=template[0].format(*data)
                if family=='attribute':answers=(data[1],data[2]);intents=('color','location')
                elif family=='transfer':answers=(data[0],data[1]);intents=('sender','recipient')
                elif family=='quantity':answers=(str(data[2]),str(data[2]+data[3]));intents=('single_count','sum')
                elif family=='lexical':answers=(data[1],data[2]);intents=('definition','example')
                else:answers=(data[1],data[2]);intents=('direct_container','outer_container')
                for i in range(2):
                    question=template[i+1].format(*data)
                    block.append(dict(family=family,topic=str(data[0]),difficulty=('easy' if i==0 else 'hard'),intent=intents[i],context=context,question=question,prompt=context+' '+question+' Answer only what is asked.',answer=answers[i]))
            # own rows [topicA-intent0, topicA-intent1, topicB-intent0, topicB-intent1]
            blocks.append(block)
        result[split]=blocks
    validate(result)
    return result


def validate(p):
    seen={k:set() for k in ('topic','prompt','answer','question')}
    for split,blocks in p.items():
        rows=[r for b in blocks for r in b]
        for b in blocks:
            check(len(b)==4 and b[0]['topic']==b[1]['topic'] and b[2]['topic']==b[3]['topic'] and b[0]['topic']!=b[2]['topic'],'contrast topic')
            check(b[0]['intent']==b[2]['intent'] and b[1]['intent']==b[3]['intent'] and b[0]['intent']!=b[1]['intent'],'contrast intent')
        for k in seen:
            s={r[k].lower() for r in rows}
            check(not s&seen[k],f'split overlap {k}');seen[k]|=s
        check(len({r['prompt'] for r in rows})==len(rows),'prompt uniqueness')
    # Entire question templates disjoint, not merely distinct entities.
    templates=[]
    for split,by_family in TEMPLATES.items():
        s={q for t in by_family.values() for q in t[1:]}
        check(not any(s&old for old in templates),'template overlap');templates.append(s)
    return True


def prepare(e,p):
    own=[];wrong_i=[];wrong_t=[]
    for i,r in enumerate(p):
        own.append(cache_example(e,r['prompt'],r['answer']))
        wrong_i.append(cache_example(e,r['prompt'],p[i^1]['answer']))
        wrong_t.append(cache_example(e,r['prompt'],p[i^2]['answer']))
    return own,wrong_i,wrong_t


def answer_budget(e,p):
    ids={}
    for split,blocks in p.items():
        for b in blocks:
            for r in b:
                t=e.tokenizer.encode(' '+r['answer'],add_eos=True)
                check(len(set(zip(t,t[1:],t[2:])))==len(t)-2 if len(t)>=3 else True,'canonical no-repeat trigram blocked')
                ids[r['prompt']]=len(t)
    cap=max(24,max(ids.values())+1);check(cap<=e.max_new_tokens,'actual decode budget')
    return cap,ids


def projected_step(loop,opt,loss):
    loss.backward();torch.nn.utils.clip_grad_norm_(loop.parameters(),1.,error_if_nonfinite=True)
    before={k:v.detach().clone() for k,v in loop.state_dict().items()};opt.step();accepted=True;projection=1.;proposal=loop.bound()
    try:
        check(math.isfinite(proposal),'bound')
        if proposal>.95:
            projection=.95/proposal
            with torch.no_grad():
                eye=torch.eye(loop.d);loop.w_hh.copy_(projection*(eye+loop.w_hh)-eye)
                for k in ('w_hs','w_sh','w_ss'):getattr(loop,k).mul_(projection)
        bound=loop.guard()
    except ValueError:
        loop.load_state_dict(before);opt.state.clear();accepted=False;projection=0.;bound=loop.guard()
    return accepted,projection,bound


def fit(e,cache,train,seed,epochs,arm,contrast,fixed,chain):
    torch.manual_seed(seed);loop=Loop46();opt=torch.optim.AdamW([dict(params=[loop.w_out],lr=.002),dict(params=[p for n,p in loop.named_parameters() if n!='w_out'],lr=.0001)],weight_decay=0.)
    rng=random.Random(seed);step=0;opened=None
    for epoch in range(epochs):
        order=list(range(len(train)));rng.shuffle(order)
        for k in order:
            own,wi,wt=cache[k];opt.zero_grad(set_to_none=True)
            soft=[tail(e,loop,r,soft=True,fixed=fixed,commit=True) for r in own]
            si=[tail(e,loop,r,soft=True,fixed=fixed) for r in wi];st=[tail(e,loop,r,soft=True,fixed=fixed) for r in wt]
            hard=[tail(e,loop,r,soft=False,fixed=fixed) for r in own]
            ce=sum(x[0] for x in soft)/sum(x[1] for x in soft);hc=sum(x[0] for x in hard)/sum(x[1] for x in hard)
            core=[p for n,p in loop.named_parameters() if n not in ('w_out','halt_w','halt_b')]
            grads=torch.autograd.grad(ce,core,retain_graph=True,allow_unused=True);gn=math.sqrt(sum(float(g.detach().double().square().sum()) for g in grads if g is not None))
            if opened is None and float(loop.w_out.detach().norm())>1e-8 and gn>1e-10:opened=step
            alpha=0. if opened is None or not contrast else 4.*min(1.,(step-opened)/16)
            penalty,mi,mt=intent_penalty(torch.stack([r[0] for r in soft]),torch.stack([r[0] for r in si]),torch.stack([r[0] for r in st]))
            loss=ce+.5*hc+alpha*penalty;accepted,projection,bound=projected_step(loop,opt,loss)
            committed=sum(r[4] for r in soft);check(committed==sum(r.tokens for r in own),'canonical once')
            check(sum(r[4] for r in si+st+hard)==0,'counterfactual write')
            chain.append(dict(stage='train',arm=arm,step=step,block=k,epoch=epoch,alpha=alpha,core_opened=opened,core_grad=gn,ce=float(ce.detach()),hard_ce=float(hc.detach()),loss=float(loss.detach()),intent_margin=float(mi.detach()),topic_margin=float(mt.detach()),accepted=accepted,projection=projection,bound=bound,canonical_positions=committed,persistent_writes=0,counterfactual_forwards=12,counterfactual_committed_writes=0,prompts=[r['prompt'] for r in train[k]]))
            step+=1
    return loop


@torch.no_grad()
def calibrate(e,loop,dev,target=2.):
    cdf=torch.cat([tail(e,loop,r,soft=True)[2].p.cumsum(-1).reshape(-1,4)[:,:3] for own,_,_ in dev for r in own])
    return choose_tau(cdf,target)


def each_loss(logits,target):
    return F.cross_entropy(logits[target!=-100].float(),target[target!=-100],reduction='none')


@torch.no_grad()
def evaluate(e,loop,cache,blocks,tau,fixed,chain,arm,stage):
    hist=[0]*4;by_diff={k:dict(hist=[0]*4,answer_hist=[0]*4,nll=0.,tokens=0,z=[]) for k in ('easy','hard')};mi=[];mt=[];total=ntokens=0
    for k,(own,wi,wt) in enumerate(cache):
        losses=[]
        for j,r in enumerate(own):
            loss,n,tape,logits,w=tail(e,loop,r,soft=False,fixed=fixed,tau=tau);check(w==0,'scoring writes')
            losses.append(float(loss));total+=float(loss);ntokens+=n
            h=torch.bincount(tape.depth.flatten(),minlength=5)[1:].tolist();ah=torch.bincount(tape.depth[r.target!=-100],minlength=5)[1:].tolist();hist=[a+b for a,b in zip(hist,h)];d=by_diff[blocks[k][j]['difficulty']]
            d['hist']=[a+b for a,b in zip(d['hist'],h)];d['answer_hist']=[a+b for a,b in zip(d['answer_hist'],ah)];d['nll']+=float(loss);d['tokens']+=n
            d['z'].append(float(tape.z.flatten(0,1)[:,0].mean()))
        i=[float(tail(e,loop,r,soft=False,fixed=fixed,tau=tau)[0]) for r in wi];t=[float(tail(e,loop,r,soft=False,fixed=fixed,tau=tau)[0]) for r in wt]
        mi.append((sum(i)-sum(losses))/4);mt.append((sum(t)-sum(losses))/4)
    mean=sum((i+1)*n for i,n in enumerate(hist))/sum(hist)
    for d in by_diff.values():
        d['nll']/=d['tokens'];d['mean_passes']=sum((i+1)*n for i,n in enumerate(d['hist']))/sum(d['hist']);d['mean_answer_passes']=sum((i+1)*n for i,n in enumerate(d['answer_hist']))/sum(d['answer_hist']);d['mean_first_halt_logit']=sum(d.pop('z'))/len([r for b in blocks for r in b if r['difficulty']==next(k for k,v in by_diff.items() if v is d)])
    result=dict(nll=total/ntokens,supervised_tokens=ntokens,intent=margin_stats(mi),topic=margin_stats(mt),intent_margins=mi,topic_margins=mt,hist=hist,mean_passes=mean,macs_per_token=macs(loop.d,mean),difficulty=by_diff)
    chain.append(dict(stage=stage,arm=arm,tau=tau,fixed=fixed,**result));return result


def fit_halt(e,original,cache,blocks,chain,seed,epochs,cost):
    loop=copy.deepcopy(original);before={k:digest(v.detach().contiguous().numpy().tobytes()) for k,v in loop.state_dict().items()}
    for n,p in loop.named_parameters():p.requires_grad_(n in ('halt_w','halt_b'))
    opt=torch.optim.AdamW([loop.halt_w,loop.halt_b],lr=.003,weight_decay=0.);data=[];oracle_stats={d:[0]*4 for d in ('easy','hard')}
    with torch.no_grad():
        for k,(own,_,_) in enumerate(cache):
            for i,r in enumerate(own):
                ls=torch.stack([each_loss(tail(e,loop,r,soft=False,fixed=d)[3],r.target) for d in DEPTHS],-1);target=oracle_depth_targets(ls,cost);difficulty=blocks[k][i]['difficulty'];h=torch.bincount(target,minlength=5)[1:].tolist();oracle_stats[difficulty]=[a+b for a,b in zip(oracle_stats[difficulty],h)];data.append((r,target,k,i))
                chain.append(dict(stage='train_oracle',arm='halt',block=k,row=i,difficulty=difficulty,loss_by_depth=ls.tolist(),targets=target.tolist(),cost=cost,committed_writes=0,counterfactual_committed_writes=0))
    rng=random.Random(seed);step=0
    for _ in range(epochs):
        order=list(range(len(data)));rng.shuffle(order)
        for index in order:
            r,y,k,i=data[index];opt.zero_grad(set_to_none=True);tape=loop(r.h,r.state,r.c,r.mask,soft=True);p=tape.p[r.target!=-100]
            loss=halt_supervision(p,y);loss.backward();torch.nn.utils.clip_grad_norm_([loop.halt_w,loop.halt_b],1.,error_if_nonfinite=True);opt.step();bound=loop.guard()
            chain.append(dict(stage='halt_train',arm='halt',step=step,block=k,row=i,loss=float(loss.detach()),bound=bound,canonical_positions=0,persistent_writes=0,counterfactual_committed_writes=0,accepted=True));step+=1
    after={k:digest(v.detach().contiguous().numpy().tobytes()) for k,v in loop.state_dict().items()};changed=[k for k in before if before[k]!=after[k]];check(set(changed)<= {'halt_w','halt_b'} and changed,'isolated halt head')
    chain.append(dict(stage='halt_scope',changed=changed,oracle_stats=oracle_stats,cost=cost));return loop,oracle_stats


def normalized(s):return ' '.join(s.strip().casefold().split())


def mentions(reply,answer):return re.search(r'(?<!\w)'+re.escape(normalized(answer))+r'(?!\w)',normalized(reply)) is not None


def generate(e,loop,blocks,tau,fixed,arm,stage,chain,cap,mode='live'):
    out=[];c=torch.zeros(1,62)
    for k,b in enumerate(blocks):
        for i,r in enumerate(b):
            local=copy.copy(e);route=Route(e.model,loop,c,c.bool(),mode,fixed=fixed,tau=tau);local.model=route
            start=time.perf_counter_ns();reply=local.complete('user: '+r['prompt']+'\nassistant:',max_tokens=cap,temperature=0,use_cache=True);latency=time.perf_counter_ns()-start
            own=r['answer'];wi=b[i^1]['answer'];wt=b[i^2]['answer'];row=dict(stage=stage,arm=arm,block=k,row=i,topic=r['topic'],intent=r['intent'],difficulty=r['difficulty'],prompt=r['prompt'],reply=reply,reply_sha=digest(reply.encode()),exact=normalized(reply)==normalized(own),wrong_intent_exact=normalized(reply)==normalized(wi),wrong_topic_exact=normalized(reply)==normalized(wt),target_mentioned=mentions(reply,own),wrong_intent_mentioned=mentions(reply,wi),wrong_topic_mentioned=mentions(reply,wt),hist=route.executed_histogram,passes=route.total_passes,committed_writes=route.committed_writes,counterfactual_committed_writes=0,latency_ns=latency,loop_cache_bytes=route.peak_loop_cache_bytes)
            if mode!='off':check(sum(row['hist'])==row['committed_writes'] and sum((x+1)*v for x,v in enumerate(row['hist']))==row['passes'],'actual native skip')
            chain.append(row);out.append(row)
    return dict(rows=len(out),exact=sum(r['exact'] for r in out),wrong_intent_exact=sum(r['wrong_intent_exact'] for r in out),wrong_topic_exact=sum(r['wrong_topic_exact'] for r in out),target_mentioned=sum(r['target_mentioned'] for r in out),wrong_intent_mentioned=sum(r['wrong_intent_mentioned'] for r in out),wrong_topic_mentioned=sum(r['wrong_topic_mentioned'] for r in out),neither_mentioned=sum(not(r['target_mentioned'] or r['wrong_intent_mentioned'] or r['wrong_topic_mentioned']) for r in out))


def run(checkpoint,output,seed=4651,epochs=24,halt_epochs=8):
    torch.set_num_threads(2);e=engine(checkpoint);path=Path(output);path.mkdir(parents=True,exist_ok=False);chain=Chain(path/'events.jsonl');p=plan();cap,lengths=answer_budget(e,p);(path/'plan.json').write_bytes(canonical(p))
    chain.append(dict(stage='locked',pin=PIN,plan_sha=digest(canonical(p)),seed=seed,epochs=epochs,halt_epochs=halt_epochs,cap=cap,answer_tokens=lengths,train_blocks=len(p['train']),dev_blocks=len(p['dev']),test_blocks=len(p['test']),targets='native context-grounded intent/topic, not independent recall',oracle_depths=DEPTHS,oracle_cost_if_dev_acquisition_measurable=.03,decoder_unchanged=True,production_pin_changed=False))
    c=torch.zeros(1,62);preflight(e.model,Loop46(),c,c.bool());chain.append(dict(stage='preflight',exact_native_zero=True))
    train=[prepare(e,b) for b in p['train']];dev=[prepare(e,b) for b in p['dev']]
    arms={};results={}
    for arm,contrast,fixed in [('ce',False,None),('intent',True,None),('fixed2',True,2)]:
        loop=fit(e,train,p['train'],seed,epochs,arm,contrast,fixed,chain);tau,pred=calibrate(e,loop,dev) if fixed is None else (.99,2.);d=evaluate(e,loop,dev,p['dev'],tau,fixed,chain,arm,'dev_calibration');chain.append(dict(stage='threshold',arm=arm,tau=tau,predicted_mean=pred,dev_only=True));arms[arm]=(loop,tau,fixed);results[arm]={'dev':d};print(arm,'dev',d['nll'],d['intent']['mean'],d['topic']['mean'],flush=True)
    cost=.03 if results['intent']['dev']['intent']['acquisition_measurable'] and results['intent']['dev']['topic']['acquisition_measurable'] else 0.
    loop,oracle=fit_halt(e,arms['intent'][0],train,p['train'],chain,seed,halt_epochs,cost);tau,pred=calibrate(e,loop,dev);d=evaluate(e,loop,dev,p['dev'],tau,None,chain,'halt','dev_calibration');chain.append(dict(stage='threshold',arm='halt',tau=tau,predicted_mean=pred,dev_only=True));arms['halt']=(loop,tau,None);results['halt']={'dev':d};print('halt dev',d['nll'],d['mean_passes'],flush=True)
    # Test representations first prepared only after all optimization and thresholds locked.
    test=[prepare(e,b) for b in p['test']];chain.append(dict(stage='test_opened',training_complete=True,thresholds_frozen=True))
    results['bypass']={'generation':generate(e,Loop46(),p['test'],.99,None,'bypass','test_generation',chain,cap,mode='off')}
    for arm,(loop,tau,fixed) in arms.items():
        results[arm]['test']=evaluate(e,loop,test,p['test'],tau,fixed,chain,arm,'test_teacher_forced');results[arm]['generation']=generate(e,loop,p['test'],tau,fixed,arm,'test_generation',chain,cap)
        print(arm,'test',results[arm]['test']['nll'],results[arm]['generation'],flush=True)
    for d in (1,2,4):
        results['halt']['same_weights_fixed'+str(d)]=evaluate(e,arms['halt'][0],test,p['test'],arms['halt'][1],d,chain,'halt_fixed'+str(d),'test_teacher_forced')
    sha=save_sidecar(arms['halt'][0],path/'halt_sidecar.pt',chain.head,epochs*len(train)+halt_epochs*len(train)*4)
    chain.append(dict(stage='weights',sidecar_sha=sha,live_routing=False))
    summary=dict(schema='loop46-context-intent-depth/v1',pin=PIN,seed=seed,arms=results,oracle_stats=oracle,oracle_cost=cost,sidecar_sha=sha,production_pin_changed=False,decoder_unchanged=True,live_routing_earned=False,head=chain.head,rows=chain.count)
    (path/'summary.json').write_bytes(canonical(summary));print(json.dumps(summary,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');p.add_argument('--epochs',type=int,default=24);p.add_argument('--halt-epochs',type=int,default=8);a=p.parse_args();run(a.checkpoint,a.output,epochs=a.epochs,halt_epochs=a.halt_epochs)
