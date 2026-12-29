"""Measured continuation correction: learned support states, not fixed step scripts.
The native hidden state selects between separately taught latent support states;
no target token override, EOS forcing, or new Hebbian write. New untouched seeds.
"""
import argparse,math
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,design,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep

@torch.no_grad()
def capture(m,ids,past=None):
    states=[];hook=m.hebbian.register_forward_hook(lambda module,args,out:states.append(out[0][:,-1].detach()))
    try:o=m(torch.tensor([ids]),past_key_values=past,use_cache=True,condition54=torch.zeros(1,62))
    finally:hook.remove()
    return o,states[0]

def fit(e,d):
    m=e.model;rows,sp,qp,t,h0,h1,w,g,sim=d;states=torch.stack((h0,h1),dim=1);targets=torch.stack((t,torch.full_like(t,e.tokenizer.eos_id)),dim=1);v=torch.nn.Parameter(torch.zeros_like(states));radius=.5*states.norm(dim=-1,keepdim=True);opt=torch.optim.AdamW([v],lr=.04,weight_decay=0)
    for _ in range(192):
        opt.zero_grad();z=m.norm(states+v)@m.token.weight.T;l=F.cross_entropy(z.reshape(-1,z.shape[-1]),targets.reshape(-1));l.backward();opt.step()
        with torch.no_grad():v.mul_((radius/v.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.))
    return states,v.detach()

def eval_run(e,d,memory,temp,arms=('authentic','shuffled','zero')):
    rows,sp,qp,t,h0,h1,w,g,sim=d;states,v=memory;m=e.model;tok=e.tokenizer;records=[];summary={};support_sha=sha(canonical([{'prompt':p,'target':r['answer']} for p,r in zip(sp,rows)]));
    for arm in arms:
        val=v if arm=='authentic' else v.roll(1,0) if arm=='shuffled' else torch.zeros_like(v);hkeys=w@states.reshape(len(rows),-1);hkeys=hkeys.reshape(len(rows),2,256);rv=(w@val.reshape(len(rows),-1)).reshape(len(rows),2,256);hits=full=ended=0
        for i,p in enumerate(qp):
            tokens=[];past=None;ids=tok.encode(p,add_bos=True);selected=[]
            with torch.no_grad():
                for _ in range(8):
                    o,h=capture(m,ids,past);past=o['past_key_values'];phase=F.normalize(h,dim=-1)@F.normalize(hkeys[i],dim=-1).T;att=(phase/temp).softmax(-1);r=g[i]*(att@rv[i]);selected.append([float(x) for x in att[0]]);h2=ContextMemoryRead(r,'owner','TAUGHT',support_sha).apply(h[:,None,:])[:,0];z=(m.norm(h2)@m.token.weight.T)[0];nxt=int(z.argmax());
                    if nxt==tok.eos_id:break
                    tokens.append(nxt);ids=[nxt]
            reply=tok.decode(tokens);first=bool(tokens and tokens[0]==int(t[i]));exact=reply.strip()==rows[i]['answer'].strip();hits+=first;full+=exact;ended+=nxt==tok.eos_id;records.append({'arm':arm,'prompt':p,'target':rows[i]['answer'],'reply_verbatim':reply,'first_correct':first,'full_exact':exact,'eos':nxt==tok.eos_id,'phase_weights':selected})
        summary[arm]={'n':len(rows),'first_correct':hits,'full_exact':full,'eos':ended}
    return summary,records
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False);e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);dev=prep(e,341,12);v=fit(e,dev);grid=[]
 for temp in (.05,.15,.3):
  r,_=eval_run(e,dev,v,temp,('authentic',));grid.append({'temperature':temp,'scores':r});print('DEV',grid[-1],flush=True)
 chosen=max(grid,key=lambda x:(x['scores']['authentic']['full_exact'],x['scores']['authentic']['first_correct']))['temperature'];(out/'dev.json').write_bytes(canonical({'dev_seed':341,'grid':grid,'selected_temperature':chosen,'test_seeds':[347,349,353],'scope':'support-only latent; not forced tokens'})+b'\n');print('LOCKED',chosen,flush=True)
 for seed in (347,349,353):
  d=prep(e,seed,16);r,raw=eval_run(e,d,fit(e,d),chosen);(out/f'{seed}.json').write_bytes(canonical({'seed':seed,'temperature':chosen,'scores':r,'full_verbatim':raw,'production_changed':False})+b'\n');print('TEST',seed,r,flush=True)
