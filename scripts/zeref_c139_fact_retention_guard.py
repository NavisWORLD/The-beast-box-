"""Exact C139 native final-block factual retention experiment, disposable copy.
No teacher, retrieval, history, sensors or contextual memory during scoring.
No evaluation question is optimized; no altered production checkpoint is saved.
"""
import argparse,copy,hashlib,json,math,random,re,time
from pathlib import Path
import torch
from torch.nn import functional as F
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import parameter_hash,hash_file

PIN='ceba4735766d5fdca48dbb7101e44b0c66d5b8f6138886ee2484bffbc7250640'
SEED=7390139
# Original concise factual statements; this is a bounded diagnostic, not a new corpus admission.
FACTS=[
 ('isthmus',' a narrow strip of land connecting two lands.',('land','connect')),
 ('gnomon',' a rod that casts a shadow.',('rod','shadow')),
 ('hygrometer',' an instrument that measures humidity.',('measure','humidity')),
 ('moraine',' debris deposited by a glacier.',('debris','glacier')),
 ('rhizome',' an underground horizontal stem.',('underground','stem')),
 ('fulcrum',' the pivot of a lever.',('pivot','lever')),
]
CONTROL=[
 ('estuary',' a river mouth where fresh and salt water mix.',('river','water')),
 ('sextant',' an instrument that measures angles.',('instrument','angle')),
 ('barometer',' an instrument that measures air pressure.',('air','pressure')),
 ('dune',' a mound of windblown sand.',('sand','wind')),
 ('tuber',' a swollen underground storage structure.',('underground','storage')),
 ('pulley',' a wheel with a rope or belt.',('wheel','rope')),
]
WASH=[
 ('sepal',' a protective part of a flower bud.',('flower','bud')),
 ('anemometer',' an instrument measuring wind speed.',('wind','speed')),
 ('stalactite',' a mineral formation hanging from a ceiling.',('mineral','ceiling')),
 ('sundial',' a device showing time by a shadow.',('time','shadow')),
 ('lumen',' a unit of light output.',('light','unit')),
 ('isotope',' atoms of one element with different neutron counts.',('atom','neutron')),
 ('tendon',' tissue that connects muscle to bone.',('muscle','bone')),
 ('kiln',' a furnace used for firing materials.',('furnace','fir')),
]
SUPPORT=("Explain the term {name} briefly.","Give a concise factual description of {name}.","Write a definition for the word {name}.")
QUERY=("What is meant by {name}?","Suppose I am unfamiliar with {name}. What is it?")
WASH_FORMS=("Describe {name} in a short statement.","Explain the meaning of {name}.","Tell me the basic definition of {name}.")
def frame(q):return 'user: '+q+'\nassistant:'
def norm(x):return ' '.join(x.lower().split()).strip(' .!?')
def plan():
 def rows(items,role,forms):
  return [dict(name=k,answer=a,keywords=list(words),role=role,support=[frame(f.format(name=k)) for f in forms],queries=[frame(f.format(name=k)) for f in QUERY]) for k,a,words in items]
 return dict(taught=rows(FACTS,'taught',SUPPORT),control=rows(CONTROL,'control',SUPPORT),wash=rows(WASH,'wash',WASH_FORMS))
def save(path,obj):path.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
def digest(x):return hashlib.sha256(x).hexdigest()
@torch.no_grad()
def capture(e,prompt,answer):
 tok=e.tokenizer; prefix=tok.encode(prompt,add_bos=True); target=tok.encode(answer,add_eos=True)
 ids=torch.tensor([prefix+target[:-1]]); seen=[];m=e.model
 hook=m.blocks[-1].register_forward_pre_hook(lambda mod,args:seen.append(tuple(x.detach().clone() for x in args[:3])))
 try: actual=m(ids)['logits'][0,len(prefix)-1:len(prefix)-1+len(target)].detach()
 finally: hook.remove()
 assert len(seen)==1
 h,s,mask=seen[0]
 return dict(h=h[0],s=s[0],length=ids.shape[1],start=len(prefix)-1,target=torch.tensor(target),actual=actual)
def batchify(rows):
 L=max(r['length'] for r in rows);K=max(len(r['target']) for r in rows)
 h=torch.stack([F.pad(r['h'],(0,0,0,L-r['length'])) for r in rows]);s=torch.stack([F.pad(r['s'],(0,0,0,L-r['length'])) for r in rows])
 lengths=torch.tensor([r['length'] for r in rows]);mask=torch.arange(L)[None,:]<lengths[:,None]
 pos=torch.stack([F.pad(torch.arange(r['start'],r['start']+len(r['target'])),(0,K-len(r['target']))) for r in rows])
 y=torch.stack([F.pad(r['target'],(0,K-len(r['target'])),value=-100) for r in rows])
 return h,s,mask,pos,y
def logits(m,b):
 h,s,mask,pos,y=b
 x,*_=m.blocks[-1](h,s,mask);x,*_=m.hebbian(x)
 end=x[torch.arange(len(pos))[:,None],pos]
 return m.norm(end)@m.token.weight.T
def losses(m,b):
 y=b[-1];z=logits(m,b)
 ll=F.cross_entropy(z.transpose(1,2),y,ignore_index=-100,reduction='none')
 return ll.sum(1)/(y!=-100).sum(1)
def linear(params):return torch.cat([p.detach().flatten() for p in params])
@torch.no_grad()
def restore(params,v):
 i=0
 for p in params:
  n=p.numel();p.copy_(v[i:i+n].view_as(p));i+=n
def cap(v,anchor,radius):
 d=v-anchor;n=float(d.norm())
 return v if n<=radius else anchor+d*(radius/max(n,1e-12))
def score(e,rows,stage,out,include_original=False):
 vals=[]
 for r in rows:
  for form,q in ([('original',r['support'][0])] if include_original else [])+[(f'heldout{i}',q) for i,q in enumerate(r['queries'])]:
   reply=e.complete(q,max_tokens=24,temperature=0,seed=SEED,timeout=45,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=None)
   assert e.last_metrics['condition54_applied'] is False
   rr=norm(reply);words=all(w in rr for w in r['keywords'])
   vals.append(dict(role=r['role'],name=r['name'],form=form,prompt=q,answer=r['answer'],reply_verbatim=reply,exact=rr==norm(r['answer']),keyword_hit=words,tokens=e.last_metrics['generated_tokens']))
 result={}
 for role in sorted({r['role'] for r in vals}):
  v=[r for r in vals if r['role']==role and r['form'].startswith('heldout')]
  result[role]=dict(planned=len(v),exact=sum(r['exact'] for r in v),keywords=sum(r['keyword_hit'] for r in v))
 save(out/f'{stage}-native.json',vals);print('SCORE',stage,json.dumps(result),flush=True);return result
def main():
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('out',type=Path);p.add_argument('--acquire',type=int,default=256);p.add_argument('--interference',type=int,default=320);a=p.parse_args()
 a.out.mkdir(exist_ok=False,parents=True);torch.manual_seed(SEED);e=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN)
 assert e.metadata['training_steps']==62704 and len(e.model.blocks)==46
 m=e.model;m.eval();m.requires_grad_(False);params=list(m.blocks[-1].parameters());initial=linear(params);full=parameter_hash(m);original_disk=hash_file(Path(a.checkpoint)/'model.safetensors')
 pl=plan();allr=pl['taught']+pl['control']+pl['wash'];qs=[q for r in allr for q in r['support']+r['queries']];assert len(set(qs))==len(qs)
 locked=dict(pin=PIN,seed=SEED,plan=pl,acquisition=a.acquire,interference=a.interference,train_only_guards=True,acquisition_radius=.25,interference_radius=.5,beta=.5,support_loss_slack=.35,backtracks=[1,.5,.25,.125,.0625],max_tokens=24,teacher=False,retrieval=False,history=False,senses=False,context_memory=False,success_rule='old heldout keyword and exact retention >=80% of immediate, new heldout >=80% of wash-only, no control exact; narrow panel only')
 save(a.out/'locked-plan.json',locked)
 summary=dict(schema='zeref-c139-finite-loss-retention-guard/v1',checkpoint_sha256=PIN,pin=62704,parameters=sum(p.numel() for p in params),plan_sha256=digest((a.out/'locked-plan.json').read_bytes()),production_changed=False,condition54='off',query_teacher='off',query_retrieval='off')
 old=[capture(e,q,r['answer']) for r in pl['taught'] for q in r['support']]
 wash=[capture(e,q,r['answer']) for r in pl['wash'] for q in r['support']]
 maxerr=0.
 for r in old+wash:
  b=batchify([r]);z=logits(m,b)[0,:len(r['target'])];maxerr=max(maxerr,float((r['actual']-z).abs().max()));assert torch.allclose(z,r['actual'],rtol=2e-5,atol=2e-4)
 summary['native_cache_max_error']=maxerr
 print('LOCK',summary,flush=True)
 summary['baseline']=score(e,pl['taught']+pl['control']+pl['wash'],'baseline',a.out)
 for p in params:p.requires_grad_(True)
 rng=random.Random(SEED);opt=torch.optim.AdamW(params,lr=.002,weight_decay=0);r0=min(20.,.25*float(initial.norm()));R=min(40.,.5*float(initial.norm()))
 for step in range(1,a.acquire+1):
  b=batchify([old[i] for i in rng.sample(range(len(old)),4)])
  loss=losses(m,b).mean();opt.zero_grad(set_to_none=True);loss.backward();torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step();restore(params,cap(linear(params),initial,r0))
  if step%32==0: print('ACQUIRE',step,float(loss.detach()),flush=True)
 acquired=linear(params);old_all=batchify(old)
 with torch.no_grad(): old_ce=losses(m,old_all).detach();limit=old_ce+.35
 summary['acquired_support_ce']=old_ce.tolist()
 summary['immediate']=score(e,pl['taught']+pl['control'],'immediate',a.out,include_original=True)
 save(a.out/'progress.json',summary)
 # Shared deterministic budgets. Evaluations never steer the optimization.
 rng=random.Random(SEED+1);schedule=[(rng.sample(range(len(wash)),4),rng.sample(range(len(old)),4)) for _ in range(a.interference)]
 for arm in ('wash_only','fixed_replay','finite_guard'):
  restore(params,acquired);opt=torch.optim.AdamW(params,lr=.002,weight_decay=0);logs=[]
  for step,(wi,oi) in enumerate(schedule,1):
   b1=batchify([wash[i] for i in wi]);b2=batchify([old[i] for i in oi])
   lw=losses(m,b1).mean();ls=losses(m,b2).mean()
   gw=torch.autograd.grad(lw,params);gs=torch.autograd.grad(ls,params)
   grad_dot=sum(float((x*y).sum()) for x,y in zip(gw,gs));ss=sum(float((x*x).sum()) for x in gs)
   projection=min(0.,grad_dot)/max(ss,1e-12) if arm=='finite_guard' else 0.
   beta=0 if arm=='wash_only' else .5
   opt.zero_grad(set_to_none=True)
   for p,g,h in zip(params,gw,gs):p.grad=(g-projection*h+beta*h).detach()
   before=linear(params);oldopt=copy.deepcopy(opt.state_dict()) if arm=='finite_guard' else None
   torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True);opt.step()
   proposed=cap(linear(params),initial,R);restore(params,proposed)
   alpha=1.;checks=0;excess=None
   if arm=='finite_guard':
    # Both the previous point and the trust-ball proposal are inside the ball;
    # convex interpolation stays inside. Check actual finite loss, not just direction.
    alpha=0.
    for t in (1.,.5,.25,.125,.0625):
     restore(params,before+t*(proposed-before));checks+=1
     with torch.no_grad():excess=float((losses(m,old_all)-limit).max())
     if excess<=1e-5:alpha=t;break
    if alpha==0.:restore(params,before);opt.load_state_dict(oldopt)
   logs.append(dict(step=step,alpha=alpha,checks=checks,support_excess=excess,wash_ce=float(lw.detach()),support_ce=float(ls.detach()),gradient_dot=grad_dot))
   if step%32==0: print('INTERFERENCE',arm,step,logs[-1],flush=True)
  with torch.no_grad():summary[arm]=dict(committed=sum(x['alpha']>0 for x in logs),attempts=len(logs),backtrack_checks=sum(x['checks'] for x in logs),old_support_ce=losses(m,old_all).tolist())
  save(a.out/f'{arm}-updates.json',logs)
  summary[arm]['native']=score(e,pl['taught']+pl['control']+pl['wash'],arm,a.out)
  save(a.out/'progress.json',summary)
 restore(params,initial);summary['restored_parameter_hash']=parameter_hash(m)==full;summary['disk_hash_unchanged']=hash_file(Path(a.checkpoint)/'model.safetensors')==original_disk==PIN
 assert summary['restored_parameter_hash'] and summary['disk_hash_unchanged']
 save(a.out/'summary.json',summary);print('FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':main()
