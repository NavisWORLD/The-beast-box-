"""Cycle129 frozen-native-output synaptic diagnostic. Not a live promotion.

All optimizer updates affect only an additive output projection of the existing
32-channel Hebbian read, not base weights. Association retention on taught
training identities is a diagnostic; separate unseen identities are exposed
only by support (never optimizer), scored on disjoint query templates.
"""
import argparse, hashlib, json, random, re, time
from pathlib import Path
import torch
import torch.nn.functional as F
from beastbox.zeref_synaptic_consolidation import step, retrieve, importance_penalty, SynapticPolicy, unit
from rawrphos.inference.engine import Engine

PIN='3061a7357d7016e10946e84321b0078495bcdd315ca8885bd61445fdb448bc37'
CHECKS=(0,320,1280,5120)
ARMS=('A_bypass','B_existing','C_normalized_ewc','D_retrieval')
FORMS=('The assigned code of {name} is', 'Record the code for {name}:', 'Which code belongs to {name}?', 'For the named record {name}, identify its code.', 'Coded entry for {name}; the entry reads', 'Retrieve the assigned word of {name}.')

def canonical(o):return json.dumps(o,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()

def design(tok,seed):
    rng=random.Random(seed); candidates=[]
    for i in range(4,tok.vocab_size):
        word=tok.decode([i])
        if re.fullmatch(r' [a-z]{3,10}',word) and tok.encode(word)==[i]:candidates.append((word,i))
    rng.shuffle(candidates); assert len(candidates)>=80
    data={}; used=set()
    for group,n,offset in [('train',32,0),('wash',16,32),('held',32,48)]:
        members=[]
        for i in range(n):
            while True:
                name='Z'+''.join(rng.choices('bcdfghjklmnpqrstvwxyz',k=6))
                if name not in used:used.add(name);break
            word,token=candidates[offset+i];members.append({'identity':name,'answer':word,'token':token})
        data[group]=members
    assert len({r['token'] for group in data.values() for r in group})==80
    return data

@torch.no_grad()
def extract(e,prompt):
    model=e.model; captured=[]
    def hook(mod,args):captured.append(args[0].clone())
    h=model.hebbian.register_forward_pre_hook(hook)
    try:out=model(torch.tensor([e.tokenizer.encode(prompt,add_bos=True)]),condition54=torch.zeros(1,62))['logits'][0,-1]
    finally:h.remove()
    x=captured[0]; m=model.hebbian; z=m.norm(x);q=torch.tanh(m.q(z));k=torch.tanh(m.k(z));v=torch.tanh(m.v(z));fast=torch.zeros(1,32,32); cf=fast.clone();slow=fast.clone()
    for i in range(q.shape[1]):
        r=(fast@q[:,i,:,None]).squeeze(-1); c=(cf@q[:,i,:,None]).squeeze(-1)
        fast=m.decay*fast+m.rate*v[:,i,:,None]*k[:,i,None,:];fast=fast/fast.flatten(1).norm(dim=-1).clamp_min(1.)[:,None,None]
        cf,slow=step(cf,slow,k[:,i],v[:,i],1.,0.)
    b=model.norm(x[:,-1]+torch.sigmoid(m.gate_logit)*m.out(r)) @ model.token.weight.T
    assert torch.allclose(out,b[0],atol=2e-5,rtol=1e-5),float((out-b[0]).abs().max())
    return x[0,-1].clone(),q[0,-1].clone(),r[0].clone(),c[0].clone(),float(fast.norm()),float(cf.norm())

class Probe:
    def __init__(self,e,rows):
        self.e=e;self.rows=rows;self.x=torch.stack([r[0] for r in rows]);self.q=torch.stack([r[1] for r in rows]);self.r=torch.stack([r[2] for r in rows]);self.c=torch.stack([r[3] for r in rows]);self.y=torch.tensor([r['token'] for r in []],dtype=torch.long)
    def logits(self,delta,arm,indices,memory=None):
        m=self.e.model; x=self.x[indices];v={'A_bypass':self.q,'B_existing':self.r,'C_normalized_ewc':self.c,'D_retrieval':self.c}[arm][indices]
        if memory is not None:v=v+memory
        base=m.hebbian.out.weight if arm!='A_bypass' else torch.zeros_like(m.hebbian.out.weight)
        return m.norm(x+torch.sigmoid(m.hebbian.gate_logit)*F.linear(v,base+delta))@m.token.weight.T

def run(e,seed,out,acq,steps):
    rng=random.Random(seed+100); plan=design(e.tokenizer,seed); rows=[];meta=[]; splits={}
    for group,forms in [('train',(0,1,2,3)),('wash',(0,1)),('held',(4,5))]:
        for f in forms:
            ids=[]
            for item in plan[group]:
                prompt='user: '+FORMS[f].format(name=item['identity'])+'\nassistant:';x=extract(e,prompt);ids.append(len(rows));rows.append(x);meta.append(dict(item,group=group,form=f,prompt=prompt))
            splits[f'{group}{f}']=ids
    out.mkdir(parents=True,exist_ok=False);(out/'plan.json').write_bytes(canonical({'seed':seed,'plan':plan,'forms':FORMS,'scope':'train answers only in optimizer; held support exposure separate; train query forms 2,3 diagnostic; all held 4,5 distinct from optimizer'}))
    p=Probe(e,rows);p.y=torch.tensor([m['token'] for m in meta]);p.meta=meta
    train=splits['train0']+splits['train1'];wash=splits['wash0']+splits['wash1'];evals={'train_original':splits['train0'],'train_transfer':splits['train2']+splits['train3'],'wash_new':splits['wash0'],'held_query':splits['held5']}
    # Same samples, order, optimizer budget and initialization for every arm.
    orders=[[rng.choice(train) for _ in range(4)] for _ in range(acq)]+[[rng.choice(wash) for _ in range(4)] for _ in range(steps)]
    records=[]; predictions=[]; checkpoints={}
    def score(delta,arm,stage,indices,kind,extra=None):
        with torch.no_grad():
            logits=p.logits(delta,arm,indices,extra); target=p.y[indices]; ans=logits.argmax(-1); loss=F.cross_entropy(logits,target,reduction='none'); hits=ans.eq(target)
            for j,i in enumerate(indices):predictions.append({'arm':arm,'step':stage,'kind':kind,'prompt':meta[i]['prompt'],'target':meta[i]['answer'],'reply_first_token':e.tokenizer.decode([int(ans[j])]),'hit':bool(hits[j]),'nll':float(loss[j])})
            return {'hits':int(hits.sum()),'count':len(indices),'nll':float(loss.mean()),'diversity':int(ans.unique().numel())}
    for arm in ARMS[:3]:
        delta=torch.nn.Parameter(torch.zeros_like(e.model.hebbian.out.weight));opt=torch.optim.AdamW([delta],lr=.015,weight_decay=0); ref=None; fisher=None
        for n,batch in enumerate(orders,1):
            opt.zero_grad(); loss=F.cross_entropy(p.logits(delta,arm,batch),p.y[batch]);
            if ref is not None and arm=='C_normalized_ewc':loss=loss+importance_penalty(delta,ref,fisher,.002)
            loss.backward();gn=float(delta.grad.norm());opt.step()
            with torch.no_grad():delta.mul_(min(1.,40./max(1e-12,float(delta.norm()))))
            if n==acq:
                ref=delta.detach().clone(); g=[]
                for i in train:
                    l=F.cross_entropy(p.logits(delta,arm,[i]),p.y[[i]]);g.append(torch.autograd.grad(l,delta)[0].detach().square())
                fisher=torch.stack(g).mean(0);fisher=(fisher/fisher.mean().clamp_min(1e-12)).clamp(max=10.)
            stage=n-acq
            if stage in CHECKS and stage<=steps:
                r={'arm':arm,'step':stage,'optimizer_updates':n,'grad_norm':gn,'delta_norm':float(delta.detach().norm()),'weight_drift':float((delta.detach()-ref).norm()),'learning_rate':.015,'scores':{k:score(delta,arm,stage,v,k) for k,v in evals.items()}}
                records.append(r);print(seed,arm,stage,r['scores'],flush=True)
                if arm=='C_normalized_ewc':checkpoints[stage]=delta.detach().clone()
        torch.save(delta.detach(),out/(arm+'.pt'))
    # Separate support-only exposure: derive latent value from native CE gradient
    # on support prompt. No scored question, optimizer change or answer token injection.
    for stage,delta in checkpoints.items():
        sup=splits['held4']; query=splits['held5']; fake=torch.zeros((len(sup),32),requires_grad=True)
        l=F.cross_entropy(p.logits(delta,'D_retrieval',sup,fake),p.y[sup],reduction='sum'); g=-torch.autograd.grad(l,fake)[0].detach(); val=unit(g/g.norm(dim=-1,keepdim=True).clamp_min(1e-12));key=p.q[sup];
        authentic,att=retrieve(p.q[query],key,val); shuffle,_=retrieve(p.q[query],key,val.roll(1,0));zero=torch.zeros_like(authentic)
        r={'arm':'D_retrieval','step':stage,'optimizer_updates':acq+stage,'support_count':len(sup),'query_count':len(query),'retrieval_top1_correct':int(att.argmax(-1).eq(torch.arange(len(query))).sum()),'scores':{k:score(delta,'D_retrieval',stage,query,k,v) for k,v in [('authentic',authentic),('shuffled',shuffle),('zero',zero)]}}
        records.append(r);print(seed,'D',stage,r,flush=True)
    summary={'pin':PIN,'seed':seed,'acquisition_updates':acq,'unrelated_updates':steps,'frozen_base':True,'optimize_heldout':False,'native_first_token_only':True,'matched_optimizer_arms':True,'D_same_C_weights_and_support_only':True,'production_changed':False,'preexisting_fast_decay':e.model.config.hebbian_decay,'fast_decay_half_life_tokens':__import__('math').log(.5)/__import__('math').log(e.model.config.hebbian_decay),'actual_fast_norm_mean':sum(r[4] for r in rows)/len(rows),'corrected_fast_norm_mean':sum(r[5] for r in rows)/len(rows),'records':records}
    (out/'predictions.jsonl').write_bytes(b''.join(canonical(x)+b'\n' for x in predictions));summary['predictions_sha256']=sha((out/'predictions.jsonl').read_bytes());(out/'summary.json').write_bytes(canonical(summary));print('FINISHED',seed,summary['predictions_sha256'],flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('checkpoint');ap.add_argument('output');ap.add_argument('--seeds',nargs='+',type=int,default=[71,89,103]);ap.add_argument('--acquisition',type=int,default=256);ap.add_argument('--steps',type=int,default=5120);args=ap.parse_args()
    e=Engine(args.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);print('PIN',e.info(),flush=True)
    for seed in args.seeds:run(e,seed,Path(args.output)/str(seed),args.acquisition,args.steps)
