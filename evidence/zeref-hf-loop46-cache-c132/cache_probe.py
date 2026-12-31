import argparse,hashlib,json,torch
from pathlib import Path
from rawrphos.training.checkpoint import load_checkpoint,parameter_hash
from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar
from beastbox.zeref_hf_loop46_cache import HFCausalLoop
PIN="e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069"
p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("root");args=p.parse_args();root=Path(args.root)
torch.set_num_threads(2)
b=load_checkpoint(Path(args.checkpoint),expected_checkpoint_sha256=PIN,load_training_state=False)
m=b['model'].eval();side=HuggingFaceLoop46(m,load_hf_sidecar(root/'chunks')).eval()
before=parameter_hash(m);receipts=[]
for seed in (73619,73621):
 g=torch.Generator().manual_seed(seed)
 ids=torch.randint(2,4096,(1,12),generator=g);cond=torch.randn(1,62,generator=g).tanh()
 for mode,k,tau in [('none',None,.9),('fixed',1,.9),('fixed',2,.9),('fixed',4,.9),('soft',None,.9),('hard',None,.9),('hard',None,.5),('hard',None,.01)]:
    cont=HFCausalLoop(m,side,mode=mode,fixed_passes=k,tau=tau)
    f,fc=cont.advance(ids,scope=object(),condition62=cond)
    scope=object();cache=None;parts=[];calls=[]
    for i in range(ids.shape[1]):
        r,cache=cont.advance(ids[:,i:i+1],scope=scope,cache=cache,condition62=cond)
        parts.append(r['logits']);calls+=r['telemetry'][-2]['executed_passes']
    z=torch.cat(parts,1);err=float((f['logits']-z).abs().max())
    fast_err=float((fc.base[-1]['hebbian_fast']-cache.base[-1]['hebbian_fast']).abs().max())
    cache_err=max((float((getattr(a,n)-getattr(b,n)).abs().max()) for a,b in zip(fc.passes,cache.passes) for n in ('key','value','state')),default=0.)
    with torch.inference_mode():
        legacy=side.native_forward(m,ids,condition62=cond,mode=mode,fixed_passes=k,tau=tau)['logits']
    old_err=float((f['logits']-legacy).abs().max())
    print(seed,mode,k,tau,err,fast_err,cache_err,'legacy',old_err,'executed',calls,flush=True)
    assert torch.allclose(f['logits'],z,rtol=2e-4,atol=3e-5)
    assert fast_err<2e-5 and cache_err<3e-5
    assert calls==f['telemetry'][-2]['executed_passes']
    if mode=='hard' and tau==.01:assert calls==[1]*12
    if mode!='hard':assert torch.allclose(f['logits'],legacy,rtol=2e-4,atol=3e-5)
    # Discard a branch, verify original cache unchanged (including fast).
    oldfast=cache.base[-1]['hebbian_fast'].clone();oldpass=[p.key.clone() for p in cache.passes]
    cand,discard=cont.advance(ids[:,:1],scope=scope,cache=cache,condition62=cond)
    assert cache.positions==12 and discard.positions==13 and torch.equal(oldfast,cache.base[-1]['hebbian_fast'])
    assert all(torch.equal(a,b.key) for a,b in zip(oldpass,cache.passes))
    for kwargs in [dict(scope=object(),condition62=cond),dict(scope=scope,condition62=cond*.5)]:
        try:cont.advance(ids[:,:1],cache=cache,**kwargs);raise AssertionError('cache leaked')
        except ValueError:pass
    receipts.append(dict(seed=seed,mode=mode,fixed=k,tau=tau,logit_error=err,fast_error=fast_err,cache_error=cache_err,legacy_full_error=old_err,executed=calls,rolled_back=True,scope_rejected=True,positions=12,durable_writes=0))
assert parameter_hash(m)==before
(root/'cache-probe.json').write_text(json.dumps({'pin':PIN,'parameter_hash':before,'exact_restoration':True,'cases':receipts,'production_routed':False},indent=2)+'\n')
