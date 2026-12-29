"""Continuation root correction using actual last-token embedding plus hidden state.
Support-state keys, no arbitrary decode step index or forced output token.
"""
import argparse
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep
from scripts.zeref_synaptic_phase_memory import fit,capture

def evaluate(e,d,memory,eta,arms=('authentic','shuffled','zero')):
 rows,sp,qp,t,h0,h1,w,g,sim=d;m=e.model;tok=e.tokenizer;states,v=memory;prefix_last=torch.tensor([tok.encode(p,add_bos=True)[-1] for p in sp]);token_keys=torch.stack((m.token.weight[prefix_last],m.token.weight[t]),dim=1);summary={};raw=[];source=sha(canonical([{'prompt':p,'target':r['answer']} for p,r in zip(sp,rows)]));
 for arm in arms:
  val=v if arm=='authentic' else v.roll(1,0) if arm=='shuffled' else torch.zeros_like(v);hk=(w@states.reshape(len(rows),-1)).reshape(len(rows),2,256);tk=(w@token_keys.reshape(len(rows),-1)).reshape(len(rows),2,256);rv=(w@val.reshape(len(rows),-1)).reshape(len(rows),2,256);hits=full=ended=0
  for i,p in enumerate(qp):
   tokens=[];past=None;ids=tok.encode(p,add_bos=True);weights=[]
   with torch.no_grad():
    for _ in range(8):
     prev=m.token.weight[ids[-1]][None];o,h=capture(m,ids,past);past=o['past_key_values'];phase=(F.normalize(h,dim=-1)@F.normalize(hk[i],dim=-1).T)+eta*(F.normalize(prev,dim=-1)@F.normalize(tk[i],dim=-1).T);att=(phase/.05).softmax(-1);r=g[i]*(att@rv[i]);weights.append([float(x) for x in att[0]]);h2=ContextMemoryRead(r,'owner','TAUGHT',source).apply(h[:,None,:])[:,0];z=(m.norm(h2)@m.token.weight.T)[0];nxt=int(z.argmax());
     if nxt==tok.eos_id:break
     tokens.append(nxt);ids=[nxt]
   reply=tok.decode(tokens);first=bool(tokens and tokens[0]==int(t[i]));exact=reply.strip()==rows[i]['answer'].strip();hits+=first;full+=exact;ended+=nxt==tok.eos_id;raw.append({'arm':arm,'prompt':p,'target':rows[i]['answer'],'reply_verbatim':reply,'first_correct':first,'full_exact':exact,'eos':nxt==tok.eos_id,'phase_weights':weights})
  summary[arm]={'n':len(rows),'first_correct':hits,'full_exact':full,'eos':ended}
 return summary,raw
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False);e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);dev=prep(e,367,12);mem=fit(e,dev);grid=[]
 for eta in (0.,.5,1.,2.):
  r,_=evaluate(e,dev,mem,eta,('authentic',));grid.append({'token_weight':eta,'scores':r});print('DEV',grid[-1],flush=True)
 chosen=max(grid,key=lambda x:(x['scores']['authentic']['full_exact'],x['scores']['authentic']['first_correct']))['token_weight'];(out/'dev.json').write_bytes(canonical({'dev_seed':367,'grid':grid,'selected_weight':chosen,'test_seeds':[373,379,383]})+b'\n');print('LOCKED',chosen,flush=True)
 for seed in (373,379,383):
  d=prep(e,seed,16);r,raw=evaluate(e,d,fit(e,d),chosen);(out/f'{seed}.json').write_bytes(canonical({'seed':seed,'selected_weight':chosen,'scores':r,'full_verbatim':raw,'production_changed':False})+b'\n');print('TEST',seed,r,flush=True)
