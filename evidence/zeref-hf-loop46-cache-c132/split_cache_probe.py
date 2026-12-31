"""Actual C132 full three-graph shadow, not browser/physical device proof."""
import argparse,hashlib,json,torch,onnxruntime as ort
from pathlib import Path
from rawrphos.training.checkpoint import load_checkpoint,parameter_hash
from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar
from beastbox.zeref_hf_loop46_cache import HFCausalLoop,PassCache
from scripts.zeref_hf_loop46_export import INPUTS
PIN="e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069"
p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("root");args=p.parse_args();root=Path(args.root)
torch.set_num_threads(2)
opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
def graph(path,sha):
    assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    return ort.InferenceSession(str(path),sess_options=opts,providers=['CPUExecutionProvider'])
r=json.load(open(root/'split-shadow/export-receipt.json'))
pre=graph(root/'split-shadow/native-pre-loop.onnx',r['graphs']['native-pre-loop.onnx']['sha256'])
post=graph(root/'split-shadow/native-post-loop.onnx',r['graphs']['native-post-loop.onnx']['sha256'])
part=graph(root/'hf-loop-pass.onnx','370b512559f9b84f25e74a3b5009281568bf16c76bdc70bb77814bebeda2481e')
def numpy_args(names,args):return {n:v.detach().contiguous().numpy() for n,v in zip(names,args)}
def run(sess,names,args):return [torch.from_numpy(x) for x in sess.run(None,numpy_args(names,args))]
def ort_pass(side,h0,hprev,state,cond,k,prior):
    b=h0.shape[0];mask=torch.ones(b,prior.key.shape[2]+1,dtype=torch.bool)
    out=run(part,INPUTS,(h0,hprev,state,cond,torch.full((b,),k,dtype=torch.long),prior.key,prior.value,prior.state,mask))
    return *out[:5],PassCache(*out[5:])
b=load_checkpoint(Path(args.checkpoint),expected_checkpoint_sha256=PIN,load_training_state=False)
m=b['model'].eval();tok=b['tokenizer'];side=HuggingFaceLoop46(m,load_hf_sidecar(root/'chunks')).eval();before=parameter_hash(m)

class SplitShadow:
    def __init__(self,mode,k,tau,cond):
        self.pk=torch.zeros((46,1,4,0,64));self.pv=self.pk.clone();self.ps=torch.zeros((46,1,0,54))
        self.fast=torch.zeros((1,32,32));self.passes=();self.cond=cond
        self.control=HFCausalLoop(m,side,mode=mode,fixed_passes=k,tau=tau,executor=ort_pass)
        self.positions=0
    def feed(self,ids):
        h,s,nk,nv,ns=run(pre,['ids','pk','pv','ps','condition62'],(ids,self.pk,self.pv,self.ps,self.cond))
        ys=[];passes=self.passes;calls=[]
        for j in range(ids.shape[1]):
            y,passes,ex,used=self.control._token(h[:,j:j+1],s[:,j:j+1],self.cond,passes)
            ys.append(y);calls.append(ex)
        logits,nf=run(post,['h','fast'],(torch.cat(ys,1),self.fast))
        # Single publication point after all 3 stages complete.
        self.pk,self.pv,self.ps,self.fast,self.passes=nk,nv,ns,nf,passes
        self.positions+=ids.shape[1]
        return logits,calls

def apply(logit,gen):
    z=logit[0].clone()
    if gen:
        seen=sorted(set(gen));v=z[seen];z[seen]=torch.where(v>0,v/1.15,v*1.15)
    if len(gen)>=3:
        prefix=gen[-2:]
        for i in range(len(gen)-2):
            if gen[i:i+2]==prefix:z[gen[i+2]]=-torch.inf
    return int(z.argmax())
receipts=[]
for seed,q in [(73633,'Tell me one thing about a fern.'),(73637,'Can you name a tool that helps fix things?')]:
 g=torch.Generator().manual_seed(seed);cond=torch.randn(1,62,generator=g).tanh() if seed==73633 else torch.zeros((1,62))
 ids=torch.tensor([tok.encode('user: '+q+'\nassistant:',add_bos=True)])
 for mode,k,tau in [('none',None,.9),('fixed',2,.9),('soft',None,.9),('hard',None,.9),('hard',None,.5),('hard',None,.01)]:
    ref=HFCausalLoop(m,side,mode=mode,fixed_passes=k,tau=tau)
    scope=object();cache=None;ortm=SplitShadow(mode,k,tau,cond);gen=[];calls=[];errs=[];fast_err=[];cache_err=[]
    current=ids
    for i in range(5):
        a,cache=ref.advance(current,scope=scope,cache=cache,condition62=cond)
        z,execs=ortm.feed(current)
        x=a['logits'][:,-1]
        err=float((x-z).abs().max());errs.append(err);calls+=execs
        fast_err.append(float((cache.base[-1]['hebbian_fast']-ortm.fast).abs().max()))
        cache_err.append(max(float((torch.stack([v[n] for v in cache.base])-actual).abs().max()) for n,actual in (('key',ortm.pk),('value',ortm.pv),('state',ortm.ps))))
        assert execs==a['telemetry'][-2]['executed_passes']
        assert err<1e-4 and fast_err[-1]<2e-5 and cache_err[-1]<1e-4
        assert apply(x,gen)==apply(z,gen)
        if i==4:break
        selected=apply(z,gen);gen.append(selected);current=torch.tensor([[selected]])
        # Evaluate the selected EOS once, then terminate the shadow.
        if gen[-1]==tok.eos_id:
            a,cache=ref.advance(current,scope=scope,cache=cache,condition62=cond);z,ex=ortm.feed(current)
            calls+=ex;errs.append(float((a['logits'][:,-1]-z).abs().max()));break
    assert ortm.positions==ids.shape[1]+len(gen)==cache.positions
    row=dict(seed=seed,mode=mode,fixed=k,tau=tau,prompt=q,generated=gen,reply_verbatim=tok.decode(gen),max_logit_error=max(errs),max_fast_error=max(fast_err),max_native_cache_error=max(cache_err),executed_passes=calls,prefill_positions=ids.shape[1],selected_tokens_evaluated=len(gen),positions=ortm.positions,exact_greedy_token_parity=True,durable_writes=0)
    receipts.append(row);print(row,flush=True)
assert parameter_hash(m)==before
(root/'split-cache-probe.json').write_text(json.dumps({'pin':PIN,'base_hash':before,'exact_restoration':True,'cases':receipts,'production_routed':False},indent=2)+'\n')
