"""Native context read retention under 5120 unrelated output-projection updates.
Frozen 46-layer base; disposable owner-only support latent memory; no serving route.
Cory Shane Davis, CST. All target queries held out of optimization.
"""
import argparse, math, json, random, hashlib
from pathlib import Path
import torch
import torch.nn.functional as F
from safetensors.torch import save_file,load_file
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,FORMS,design,extract,canonical,sha

@torch.no_grad()
def native_features(e,prompts):
    pairs=[extract(e,p) for p in prompts];return torch.stack([r[0] for r in pairs]),torch.stack([r[2] for r in pairs])

def run(e,seed,out):
    out.mkdir(parents=True,exist_ok=False);m=e.model;tok=e.tokenizer;data=design(tok,seed);support=data['held'];wash=data['wash'];n=len(support)
    prompts=lambda rows,k:['user: '+FORMS[k].format(name=x['identity'])+'\nassistant:' for x in rows]
    sp=prompts(support,4);qp=prompts(support,5);wp=prompts(wash,0);target=torch.tensor([x['token'] for x in support]);wt=torch.tensor([x['token'] for x in wash]);base_out=m.hebbian.out.weight.detach().clone();gate=torch.sigmoid(m.hebbian.gate_logit).detach();decode=lambda h:m.norm(h)@m.token.weight.T
    sx,sr=native_features(e,sp);wx,wr=native_features(e,wp);sb=sx+gate*F.linear(sr,base_out)
    # Support fit only, before query hidden states are opened.
    value=torch.nn.Parameter(torch.zeros_like(sb));opt=torch.optim.AdamW([value],lr=.04,weight_decay=0);radius=.5*sb.norm(dim=-1,keepdim=True)
    for _ in range(128):
        opt.zero_grad();l=F.cross_entropy(decode(sb+value),target);l.backward();opt.step()
        with torch.no_grad():value.mul_((radius/value.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.))
    support_hash=sha(canonical([{'prompt':p,'target':r['answer'],'source':'TAUGHT'} for p,r in zip(sp,support)]));v=value.detach()
    support_sets=[set(tok.encode(p)) for p in sp];df={i:sum(i in a for a in support_sets) for i in set.union(*support_sets)}
    def key(p):
        a=torch.zeros(tok.vocab_size)
        for i in set(tok.encode(p))&df.keys():a[i]=math.log(n/df[i])
        return F.normalize(a,dim=0)
    keys=torch.stack([key(p) for p in sp]);qkeys=torch.stack([key(p) for p in qp]);sim=qkeys@keys.T;top=sim.topk(2,dim=-1).values;g=((top[:,0]>=.15)&(top[:,0]-top[:,1]>=.03)).float()[:,None];weights=(sim/.05).softmax(-1)
    qx,qr=native_features(e,qp)
    save_file({'keys':keys,'values':v},str(out/'support.safetensors'));payload=(out/'support.safetensors').read_bytes();readback=load_file(str(out/'support.safetensors'));assert torch.equal(v,readback['values']) and torch.equal(keys,readback['keys']);v=readback['values']
    # Unrelated memory: genuine different identity keys, same retrieval rule.
    # Values may be arbitrary controls because the relevance gate must refuse.
    unrelated_keys=torch.stack([key(p) for p in wp]);u_sim=qkeys@unrelated_keys.T;ut=u_sim.topk(2,dim=-1).values;ug=((ut[:,0]>=.15)&(ut[:,0]-ut[:,1]>=.03)).float()[:,None];u=ug*((u_sim/.05).softmax(-1)@v[:len(wash)])
    arms={'authentic':g*(weights@v),'shuffled':g*(weights@v.roll(1,0)),'zero':torch.zeros_like(v),'unrelated':u}
    delta=torch.nn.Parameter(torch.zeros_like(base_out));opt=torch.optim.AdamW([delta],lr=.015,weight_decay=0);rng=random.Random(seed+901);raw=[];stages=[];native_diffs=[]
    for stage in range(5121):
        if stage in (0,320,1280,5120):
            with torch.no_grad():
                h=(qx+gate*F.linear(qr,base_out+delta)).detach();scores={}
                for name,res in arms.items():
                    r=ContextMemoryRead(res,'owner','TAUGHT',support_hash).apply(h[:,None,:])[:,0];logits=decode(r);pred=logits.argmax(-1);loss=F.cross_entropy(logits,target,reduction='none');hits=pred.eq(target);scores[name]={'hits':int(hits.sum()),'n':n,'nll':float(loss.mean())};
                    for i,p in enumerate(qp):raw.append({'stage':stage,'arm':name,'prompt':p,'target':support[i]['answer'],'first_token':tok.decode([int(pred[i])]),'hit':bool(hits[i]),'nll':float(loss[i])})
                # Re-run real full native forward through optional context_memory
                # on two fixed probes per stage, not only cached head calculation.
                m.hebbian.out.weight.copy_(base_out+delta)
                try:
                    for i in (0,1):
                        ids=torch.tensor([tok.encode(qp[i],add_bos=True)]);memory=ContextMemoryRead(arms['authentic'][i:i+1],'owner','TAUGHT',support_hash);o=m(ids,condition54=torch.zeros(1,62),context_memory=memory)['logits'][0,-1];calc=decode(memory.apply(h[i:i+1,None,:])[:,0])[0];err=float((o-calc).abs().max());assert err<5e-5,err;native_diffs.append(err)
                        z=ContextMemoryRead(torch.zeros_like(arms['authentic'][i:i+1]),'owner','TAUGHT',support_hash);a=m(ids,condition54=torch.zeros(1,62),use_cache=True);b=m(ids,condition54=torch.zeros(1,62),use_cache=True,context_memory=z);assert torch.equal(a['logits'],b['logits']) and torch.equal(a['past_key_values'][-1]['hebbian_fast'],b['past_key_values'][-1]['hebbian_fast'])
                finally:m.hebbian.out.weight.copy_(base_out)
                result={'updates':stage,'scores':scores,'out_delta_norm':float(delta.norm())};stages.append(result);print(seed,result,flush=True)
        if stage==5120:break
        i=[rng.randrange(len(wash)) for _ in range(4)];opt.zero_grad();logits=decode(wx[i]+gate*F.linear(wr[i],base_out+delta));l=F.cross_entropy(logits,wt[i]);l.backward();opt.step()
        with torch.no_grad():delta.mul_(min(1.,40/max(1e-12,float(delta.norm()))))
    peak=max(x['scores']['authentic']['hits'] for x in stages);immediate=stages[0]['scores']['authentic']['hits'];
    for r in stages:
        a=r['scores']['authentic']['hits'];r['forgetting_absolute']=(peak-a)/n;r['retention_ratio']=a/peak if peak else None;r['retention_from_immediate']=a/immediate if immediate else None
    (out/'predictions.jsonl').write_bytes(b''.join(canonical(x)+b'\n' for x in raw));s={'seed':seed,'pin':PIN,'support_hash':support_hash,'support_tensor_sha256':sha(payload),'support_reload_exact':True,'retrieval_top1':int(sim.argmax(-1).eq(torch.arange(n)).sum()),'unrelated_applied':int(ug.sum()),'native_forward_max_logit_error':max(native_diffs),'zero_memory_bit_identity':True,'base_frozen':True,'optimizer_updates':5120,'train_and_query_targets_disjoint':True,'scores_first_token_only':True,'production_changed':False,'stages':stages,'predictions_sha256':sha((out/'predictions.jsonl').read_bytes())};(out/'summary.json').write_bytes(canonical(s));print('DONE',seed,s['predictions_sha256'],flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');p.add_argument('--seeds',nargs='+',type=int,default=[71,89,103]);a=p.parse_args();e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False)
 for seed in a.seeds:run(e,seed,Path(a.output)/str(seed))
