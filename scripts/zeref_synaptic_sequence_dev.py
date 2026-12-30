"""Countermeasure to measured first-token/full-reply gap.
Fit one bounded support latent against an explicitly taught answer and EOS;
use the same latent at every native decode step. No scripted output or forced EOS.
Dev seed selects objective; three untouched seeds evaluate all replies.
"""
import argparse,math,json
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,design,canonical,sha

def prep(e,seed,count):
 m=e.model;tok=e.tokenizer;rows=design(tok,seed)['held'][:count];sp=['user: The archive assigns '+r['identity']+' this code word:\nassistant:' for r in rows];qp=['user: Please retrieve the assigned label for '+r['identity']+'.\nassistant:' for r in rows];target=torch.tensor([r['token'] for r in rows]);
 @torch.no_grad()
 def hidden(ids):
  v=[];h=m.hebbian.register_forward_hook(lambda mod,args,o:v.append(o[0][0,-1].detach()))
  try:m(torch.tensor([ids]),condition54=torch.zeros(1,62))
  finally:h.remove()
  return v[0]
 ids=[tok.encode(p,add_bos=True) for p in sp];h0=torch.stack([hidden(x) for x in ids]);h1=torch.stack([hidden(x+[int(t)]) for x,t in zip(ids,target)]);sets=[set(tok.encode(p)) for p in sp];df={i:sum(i in s for s in sets) for i in set.union(*sets)}
 def key(p):
  k=torch.zeros(tok.vocab_size)
  for i in set(tok.encode(p))&df.keys():k[i]=math.log(count/df[i])
  return F.normalize(k,dim=0)
 k=torch.stack([key(p) for p in sp]);q=torch.stack([key(p) for p in qp]);sim=q@k.T;top=sim.topk(2,dim=-1).values;g=((top[:,0]>=.15)&(top[:,0]-top[:,1]>=.03)).float()[:,None];w=(sim/.05).softmax(-1);return rows,sp,qp,target,h0,h1,w,g,sim

def fit(e,d,eos_weight):
 m=e.model;rows,sp,qp,t,h0,h1,_,_,_=d;v=torch.nn.Parameter(torch.zeros_like(h0));rad=.5*torch.minimum(h0.norm(dim=-1,keepdim=True),h1.norm(dim=-1,keepdim=True));opt=torch.optim.AdamW([v],lr=.04,weight_decay=0);eo=torch.full_like(t,e.tokenizer.eos_id)
 for _ in range(256):
  opt.zero_grad();log=m.norm(h0+v)@m.token.weight.T;end=m.norm(h1+v)@m.token.weight.T;l=F.cross_entropy(log,t)+eos_weight*F.cross_entropy(end,eo);l.backward();opt.step()
  with torch.no_grad():v.mul_((rad/v.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.))
 return v.detach()

def score(e,d,v,arms=('authentic','shuffled','zero')):
 rows,sp,qp,t,h0,h1,w,g,sim=d;m=e.model;tok=e.tokenizer;results={};raw=[];source=sha(canonical([{'prompt':p,'target':r['answer']} for p,r in zip(sp,rows)]))
 variants={'authentic':g*(w@v),'shuffled':g*(w@v.roll(1,0)),'zero':torch.zeros_like(v)}
 for arm in arms:
  hits=full=ended=0;vals=variants[arm]
  with torch.no_grad():
   for i,p in enumerate(qp):
    memory=ContextMemoryRead(vals[i:i+1],'owner','TAUGHT',source);ids=torch.tensor([tok.encode(p,add_bos=True)]);o=m(ids,use_cache=True,condition54=torch.zeros(1,62),context_memory=memory);tokens=[];first_nll=float(F.cross_entropy(o['logits'][:,-1],t[i:i+1]));
    for _ in range(8):
     nxt=int(o['logits'][0,-1].argmax());
     if nxt==tok.eos_id:break
     tokens.append(nxt);o=m(torch.tensor([[nxt]]),past_key_values=o['past_key_values'],use_cache=True,condition54=torch.zeros(1,62),context_memory=memory)
    r=tok.decode(tokens);h=bool(tokens and tokens[0]==int(t[i]));exact=r.strip()==rows[i]['answer'].strip();hits+=h;full+=exact;ended+=nxt==tok.eos_id;raw.append({'arm':arm,'prompt':p,'target':rows[i]['answer'],'reply_verbatim':r,'first_correct':h,'full_exact':exact,'eos':nxt==tok.eos_id,'nll_first':first_nll})
  results[arm]={'n':len(rows),'first_correct':hits,'full_exact':full,'eos':ended}
 return results,raw
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);out=Path(a.output);out.mkdir(parents=True,exist_ok=False);d=prep(e,311,12);grid=[]
 for alpha in [.25,.5,1.]:
  v=fit(e,d,alpha);r,raw=score(e,d,v,('authentic',));grid.append({'eos_weight':alpha,'scores':r});print('DEV',grid[-1],flush=True)
 chosen=max(grid,key=lambda x:(x['scores']['authentic']['full_exact'],x['scores']['authentic']['first_correct']))['eos_weight'];(out/'dev.json').write_bytes(canonical({'dev_seed':311,'grid':grid,'chosen':chosen,'test_seeds':[313,317,331],'support_and_query_templates_disjoint':True})+b'\n');print('LOCKED',chosen,flush=True)
 for seed in (313,317,331):
  d=prep(e,seed,16);v=fit(e,d,chosen);r,raw=score(e,d,v);s={'seed':seed,'scores':r,'chosen_dev_weight':chosen,'retrieval_top1':int(d[-1].argmax(-1).eq(torch.arange(len(d[0]))).sum()),'full_verbatim':raw,'production_changed':False};(out/f'{seed}.json').write_bytes(canonical(s)+b'\n');print('TEST',seed,r,flush=True)
