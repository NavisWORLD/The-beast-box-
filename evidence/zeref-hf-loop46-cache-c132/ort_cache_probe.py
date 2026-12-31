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
raw=(root/'hf-loop-pass.onnx').read_bytes();assert hashlib.sha256(raw).hexdigest()=="370b512559f9b84f25e74a3b5009281568bf16c76bdc70bb77814bebeda2481e"
session=ort.InferenceSession(raw,sess_options=opts,providers=['CPUExecutionProvider'])
def ort_pass(side,h0,hprev,state,cond,k,prior):
    b=h0.shape[0];mask=torch.ones(b,prior.key.shape[2]+1,dtype=torch.bool)
    args=(h0,hprev,state,cond,torch.full((b,),k,dtype=torch.long),prior.key,prior.value,prior.state,mask)
    out=[torch.from_numpy(x) for x in session.run(None,{name:t.detach().contiguous().numpy() for name,t in zip(INPUTS,args)})]
    return *out[:5],PassCache(*out[5:])
b=load_checkpoint(Path(args.checkpoint),expected_checkpoint_sha256=PIN,load_training_state=False);base=b['model'].eval()
side=HuggingFaceLoop46(base,load_hf_sidecar(root/'chunks')).eval();before=parameter_hash(base)
receipts=[]
for seed in (73623,73627):
 g=torch.Generator().manual_seed(seed);ids=torch.randint(2,4096,(1,8),generator=g);cond=torch.randn(1,62,generator=g).tanh()
 for mode,k,tau in [('fixed',2,.9),('soft',None,.9),('hard',None,.9),('hard',None,.5),('hard',None,.01)]:
    a=HFCausalLoop(base,side,mode=mode,fixed_passes=k,tau=tau)
    z=HFCausalLoop(base,side,mode=mode,fixed_passes=k,tau=tau,executor=ort_pass)
    # Simulate model's native prefill and actual token-by-token decode. The
    # last two positions are separately evaluated within each session.
    aa=object();zz=object();ac=None;zc=None;maxerr=ferr=cerr=0;selected=[]
    for chunk in (ids[:,:6],ids[:,6:7],ids[:,7:]):
        x,ac=a.advance(chunk,scope=aa,cache=ac,condition62=cond)
        y,zc=z.advance(chunk,scope=zz,cache=zc,condition62=cond)
        maxerr=max(maxerr,float((x['logits']-y['logits']).abs().max()))
        ferr=max(ferr,float((ac.base[-1]['hebbian_fast']-zc.base[-1]['hebbian_fast']).abs().max()))
        cerr=max(cerr,max(float((getattr(p,n)-getattr(q,n)).abs().max()) for p,q in zip(ac.passes,zc.passes) for n in ('key','value','state')))
        assert torch.equal(x['logits'].argmax(-1),y['logits'].argmax(-1))
        assert x['telemetry'][-2]['executed_passes']==y['telemetry'][-2]['executed_passes']
        selected+=x['telemetry'][-2]['executed_passes']
    assert maxerr<3e-5 and ferr<2e-5 and cerr<3e-5
    r=dict(seed=seed,mode=mode,k=k,tau=tau,max_logit_error=maxerr,max_fast_error=ferr,max_cache_error=cerr,executed=selected,greedy_argmax_equal=True,positions=8,durable_writes=0)
    receipts.append(r);print(r,flush=True)
assert parameter_hash(base)==before
(root/'ort-cache-probe.json').write_text(json.dumps(dict(pin=PIN,base_hash=before,onnx_sha256=hashlib.sha256(raw).hexdigest(),exact_restoration=True,cases=receipts,production_routed=False),indent=2)+'\n')
