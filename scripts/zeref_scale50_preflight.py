import json, time, torch
from rawrphos.training.checkpoint import load_checkpoint
from rawrphos.architecture.model import grow_width,growth_rollback_receipt
from pathlib import Path
torch.set_num_threads(4)
p=Path('accepted-checkpoint');bundle=load_checkpoint(p,expected_checkpoint_sha256='d4c0bb79cc24f187ab5139bf669ebe856b515c26cca42e959e19953b1ec70ea9')
m,t,meta,state=(bundle[k] for k in ('model','tokenizer','metadata','state'))
print(m.parameter_count(),m.config,flush=True)
old=m.config.ffn_hidden or int(m.config.d_model*((1+5**.5)/2))
n=round((50_000_000-m.parameter_count())/(m.config.n_layers*(2*m.config.d_model+1)))
g,_=grow_width(m,n);ids=torch.tensor([t.encode('Dad: What is a flower?\nZeref: ',add_bos=True)])
r=growth_rollback_receipt(m,g,ids);print(json.dumps(r),flush=True)
with torch.no_grad():
 a=m(ids,condition54=torch.linspace(-.5,.5,62)[None],use_cache=True);b=g(ids,condition54=torch.linspace(-.5,.5,62)[None],use_cache=True)
 cd=float((a['logits']-b['logits']).abs().max());fd=float((a['past_key_values'][-1]['hebbian_fast']-b['past_key_values'][-1]['hebbian_fast']).abs().max())
print('conditioned logits',cd,'fast',fd,flush=True)
g.train();opt=torch.optim.AdamW(g.parameters(),lr=1e-4)
x=torch.tensor([t.encode('Dad: A color from light?\nZeref: Blue is a color.',add_bos=True,add_eos=True)])
def step():
 opt.zero_grad(set_to_none=True);out=g(x[:,:-1],targets=x[:,1:],condition54=torch.zeros(1,62));out['loss'].backward();grad=float(g.blocks[-1].ffn[2].weight.grad[:,old:].norm());ing=float(g.blocks[-1].ffn[0].weight.grad[old:].norm());opt.step();return out['loss'].item(),grad,ing
ts=time.monotonic();s1=step();s2=step();print('steps',s1,s2,'seconds',time.monotonic()-ts,flush=True)
# Existing historical Adam clocks are not evidence of matched retained weights.
r.update({'conditioned_max_logit_delta':cd,'fast_state_max_delta':fd,'new_columns_grad_step1':s1[1],'new_rows_grad_step1':s1[2],'new_rows_grad_step2':s2[2],'optimizer_policy':'fresh disposable AdamW, historical cycle130 moment mismatch not silently accepted','diagnostic_train_steps':2})
Path('preflight.json').write_text(json.dumps(r,indent=2))
