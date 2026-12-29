"""Follow-up to measured last-query collision and weak 32D decoder read.
Support-only learned latent residual; native frozen tied decoder, no text copy.
Not a production route, not independent recollection, not full free generation.
"""
import argparse,json,math,time
from pathlib import Path
import torch
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from scripts.zeref_synaptic_experiment import PIN,FORMS,design,canonical,sha

def run(e,seed,out):
    model=e.model; data=design(e.tokenizer,seed); su=data['held']; n=len(su)
    prompts=lambda k:['user: '+FORMS[k].format(name=x['identity'])+'\nassistant:' for x in su]
    # Only support lexical frequencies define key weights. Common template
    # and chat-role tokens receive zero IDF; no identity/answer parser.
    support=prompts(4);query=prompts(5);tok=e.tokenizer
    ids=[set(tok.encode(p)) for p in support];df={i:sum(i in a for a in ids) for i in set.union(*ids)}
    def key(p):
        v=torch.zeros(tok.vocab_size);v[list(set(tok.encode(p)))]=1.
        for i in v.nonzero().flatten().tolist():v[i]=math.log(n/max(1,df.get(i,n))) if i in df else 0.
        return F.normalize(v,dim=0)
    keys=torch.stack([key(p) for p in support]); q=torch.stack([key(p) for p in query]);sim=q@keys.T
    # No query is opened until support latent values are fitted.
    def native_hidden(p):
        x=[]
        def hook(mod,args,result):x.append(result[0][0,-1].detach())
        h=model.hebbian.register_forward_hook(hook)
        try:model(torch.tensor([tok.encode(p,add_bos=True)]),condition54=torch.zeros(1,62))
        finally:h.remove()
        return x[0]
    with torch.no_grad():base=torch.stack([native_hidden(p) for p in support])
    target=torch.tensor([x['token'] for x in su]);v=torch.nn.Parameter(torch.zeros_like(base));opt=torch.optim.AdamW([v],lr=.04,weight_decay=0.)
    # Measured support-only trust radius, at most half native hidden L2.
    radius=base.norm(dim=-1,keepdim=True)*.5
    for _ in range(128):
        opt.zero_grad();logit=model.norm(base+v)@model.token.weight.T; loss=F.cross_entropy(logit,target);loss.backward();opt.step()
        with torch.no_grad():v.mul_((radius/v.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.))
    with torch.no_grad():
        s_logits=model.norm(base+v)@model.token.weight.T; support_hit=int(s_logits.argmax(-1).eq(target).sum());support_nll=float(F.cross_entropy(s_logits,target)); qbase=torch.stack([native_hidden(p) for p in query]);
        # Top softmax with a predeclared relevance floor; no arbitrary answer
        # selection. Unrelated/ambiguous memory has gain exact zero.
        weights=(sim/.05).softmax(-1);largest,top=sim.topk(2,dim=-1);g=((largest[:,0]>=.15)&(largest[:,0]-largest[:,1]>=.03)).float()[:,None];
        original=v.detach();permuted=original.roll(1,0);z=torch.zeros_like(original);other=torch.stack([key('user: unrelated subject '+str(i)) for i in range(n)]); unrelated=(q@other.T/.05).softmax(-1)@original * 0 # zero IDF, explicit absent control
        results={};raw=[]
        for role,m in [('authentic',g*(weights@original)),('shuffled',g*(weights@permuted)),('zero',z),('unrelated',unrelated)]:
            logits=model.norm(qbase+m)@model.token.weight.T;pred=logits.argmax(-1);losses=F.cross_entropy(logits,target,reduction='none');hits=pred.eq(target)
            results[role]={'hits':int(hits.sum()),'n':n,'nll':float(losses.mean())}
            for i,p in enumerate(query):raw.append({'arm':role,'prompt':p,'target':su[i]['answer'],'first_token':tok.decode([int(pred[i])]),'hit':bool(hits[i]),'nll':float(losses[i])})
    out.mkdir(parents=True,exist_ok=False); (out/'predictions.jsonl').write_bytes(b''.join(canonical(x)+b'\n' for x in raw));s={'pin':PIN,'seed':seed,'support_steps':128,'support_hits':support_hit,'support_nll':support_nll,'retrieval_top1':int(sim.argmax(-1).eq(torch.arange(n)).sum()),'memory_applied':int(g.sum()),'rms_value_norm':float(original.norm(dim=-1).square().mean().sqrt()),'max_relative_norm':float((original.norm(dim=-1)/base.norm(dim=-1)).max()),'scores':results,'query_optimization':False,'production_changed':False,'nll_native_tied_decoder':True,'predictions_sha':sha((out/'predictions.jsonl').read_bytes())};(out/'summary.json').write_bytes(canonical(s));print(s,flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');p.add_argument('--seeds',nargs='+',type=int,default=[71,89,103]);a=p.parse_args();e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False)
 for seed in a.seeds:run(e,seed,Path(a.output)/str(seed))
