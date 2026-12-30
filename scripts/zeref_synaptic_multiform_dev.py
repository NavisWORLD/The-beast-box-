"""Dev-calibrated support fitting, new heldout seeds and verbatim native generation.
Only support forms enter fitting. Independent seed queries are never optimized.
Cory Shane Davis, CST. Experimental private context path, no production change.
"""
import argparse,math,random,json
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,design,extract,canonical,sha

SUPPORT=('Coded entry for {name}; the entry reads','The archive assigns this code word to {name}:','The record {name} has the following assigned label:')
QUERY=('Retrieve the assigned word of {name}.','Which code word is associated with the record {name}?')

def prep(e,seed):
    m=e.model;tok=e.tokenizer;data=design(tok,seed);rows=data['held'];n=len(rows);target=torch.tensor([x['token'] for x in rows]);
    def prompt(template,item):return 'user: '+template.format(name=item['identity'])+'\nassistant:'
    def h(text):
        x,_,r,_,_,_=extract(e,text);return x+torch.sigmoid(m.hebbian.gate_logit)*m.hebbian.out(r)
    sp=[[prompt(f,r) for r in rows] for f in SUPPORT];qp=[[prompt(f,r) for r in rows] for f in QUERY];
    with torch.no_grad():sb=torch.stack([torch.stack([h(p) for p in x]) for x in sp]);qb=torch.stack([torch.stack([h(p) for p in x]) for x in qp]);
    sets=[set(tok.encode(p)) for p in sp[0]];df={i:sum(i in v for v in sets) for i in set.union(*sets)}
    def key(text):
        v=torch.zeros(tok.vocab_size)
        for i in set(tok.encode(text))&df.keys():v[i]=math.log(n/df[i])
        return F.normalize(v,dim=0)
    keys=torch.stack([key(p) for p in sp[0]]);q=torch.stack([torch.stack([key(p) for p in x]) for x in qp]);sim=q@keys.T;top=sim.topk(2,dim=-1).values;gate=((top[:,:,0]>=.15)&(top[:,:,0]-top[:,:,1]>=.03)).float()[:,:,None];w=(sim/.05).softmax(-1);return rows,target,sp,qp,sb,qb,w,gate,sim

def fit(e,D,forms,steps,alpha):
    rows,t,_,_,sb,_,_,_,_=D;m=e.model;v=torch.nn.Parameter(torch.zeros_like(sb[0]));opt=torch.optim.AdamW([v],lr=.04,weight_decay=0.);radius=.5*sb[:forms].norm(dim=-1,keepdim=True).amin(0)
    for _ in range(steps):
        opt.zero_grad();z=m.norm(sb[:forms]+v[None])@m.token.weight.T;tar=t[None].expand(forms,-1);loss=F.cross_entropy(z.flatten(0,1),tar.flatten(),reduction='none').reshape(forms,-1);correct=z.gather(-1,tar[...,None]).squeeze(-1);wrong=z.masked_fill(F.one_hot(tar,z.shape[-1]).bool(),-torch.inf).amax(-1);margin=correct-wrong;l=loss.mean()+alpha*F.softplus(math.log(9)-margin).mean()+.2*loss.amax(0).mean();l.backward();opt.step()
        with torch.no_grad():v.mul_((radius/v.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.))
    return v.detach()

def score(e,D,v,raw=False):
    rows,t,sp,qp,sb,qb,w,g,sim=D;m=e.model;res=g*(w@v);results={};journal=[]
    with torch.no_grad():
        for name,r in [('authentic',res),('shuffled',g*(w@v.roll(1,0))),('zero',torch.zeros_like(res))]:
            # Explicit same query-cap contract for all arms.
            h=qb.reshape(-1,256);read=ContextMemoryRead(r.reshape(-1,256),'owner','TAUGHT',sha(canonical(sp))).apply(h[:,None])[:,0];z=(m.norm(read)@m.token.weight.T).reshape(len(QUERY),len(rows),-1);pred=z.argmax(-1);hits=pred.eq(t[None]);loss=F.cross_entropy(z.flatten(0,1),t.repeat(len(QUERY)),reduction='none');results[name]={'hits':int(hits.sum()),'n':int(hits.numel()),'nll':float(loss.mean()),'per_form':[int(x) for x in hits.sum(1)]}
            if raw:
                for k,qs in enumerate(qp):
                    for i,p in enumerate(qs):journal.append({'arm':name,'prompt':p,'target':rows[i]['answer'],'first_token':e.tokenizer.decode([int(pred[k,i])]),'hit':bool(hits[k,i])})
    return results,res,journal

def native_full(e,D,res,limit=8):
    rows,t,sp,qp,*_=D;m=e.model;out=[];support_hash=sha(canonical(sp));
    with torch.no_grad():
        for i in range(8):
            ids=torch.tensor([e.tokenizer.encode(qp[0][i],add_bos=True)]);o=m(ids,condition54=torch.zeros(1,62),use_cache=True,context_memory=ContextMemoryRead(res[0,i:i+1],'owner','TAUGHT',support_hash));tokens=[]
            for _ in range(limit):
                nxt=int(o['logits'][0,-1].argmax());
                if nxt==e.tokenizer.eos_id:break
                tokens.append(nxt);o=m(torch.tensor([[nxt]]),past_key_values=o['past_key_values'],use_cache=True,condition54=torch.zeros(1,62))
            reply=e.tokenizer.decode(tokens);out.append({'prompt':qp[0][i],'target':rows[i]['answer'],'reply_verbatim':reply,'first_token_correct':bool(tokens and tokens[0]==int(t[i])),'full_exact':reply.strip()==rows[i]['answer'].strip(),'tokens':len(tokens),'eos':nxt==e.tokenizer.eos_id})
    return out

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();o=Path(a.output);o.mkdir(parents=True,exist_ok=False);e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False)
 dev=prep(e,211);grid=[(1,128,0.),(2,256,0.),(3,256,0.),(3,256,.3),(3,512,.3)];candidates=[]
 for c in grid:
  v=fit(e,dev,*c);r,_,_=score(e,dev,v);candidates.append({'params':c,'dev':r});print('DEV',c,r,flush=True)
 selected=max(candidates,key=lambda s:(s['dev']['authentic']['hits'],-s['dev']['authentic']['nll']))['params'];(o/'dev.json').write_bytes(canonical({'seed':211,'selected':selected,'candidates':candidates,'test_seeds':[223,227,229],'templates':{'support':SUPPORT,'query':QUERY},'scope':'independent seeds; support-only fit, query never optimized'})+b'\n');print('LOCKED',selected,flush=True)
 for seed in [223,227,229]:
  D=prep(e,seed);v=fit(e,D,*selected);r,res,raw=score(e,D,v,True);f=native_full(e,D,res);summary={'seed':seed,'selected_dev_params':selected,'scores':r,'full_generation_count':len(f),'full_exact':sum(x['full_exact'] for x in f),'full_first_correct':sum(x['first_token_correct'] for x in f),'production_changed':False};(o/f'{seed}.json').write_bytes(canonical({'summary':summary,'first_tokens':raw,'full_verbatim':f})+b'\n');print('TEST',summary,flush=True)
