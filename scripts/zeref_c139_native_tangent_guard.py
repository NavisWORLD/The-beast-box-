"""Native whole-block functional trust and actual-displacement tangent projection; FFN budget control.
Public training-only anchors, no heldout gradients, no teacher/retrieval at score,
no new model layer, no normal recovery or production weight writes.
"""
import argparse, copy, hashlib, json, math, random, re
from pathlib import Path
import zeref_c139_public_full_trainer_assay as public
PIN=public.PIN
CORPUS_SHA='db0ebb5baf1f5d2f4f3c955f10d0528eb87bd21d1ce0b40422ce6300e318de3e'
ORACLE_SHA='f1ff751c98146a3cfe0917727b9b4375538dd880ade71061a95be41a2b4ab6be'
SEED=10180139
QUERY=('A reader does not know the term {name}. Give its meaning.', 'What would be a concise definition of {name} for a learner?')
ACQUIRE=192;WASH=320;LR=.002;KL_LAMBDA=1.;MEAN_KL_LIMIT=.025;ROW_KL_LIMIT=.125

def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')
def plan(source,corpus,oracle):
 base=public.plan(source)['plan'];raw=corpus.read_bytes();assert sha(raw)==CORPUS_SHA and sha(oracle.read_bytes())==ORACLE_SHA
 held=set(json.loads(oracle.read_bytes())['hashes']);topics={r['name'] for rows in base.values() for r in rows}
 for rows in base.values():
  for r in rows:
   prior=set(r['queries']);r['queries']=[public.frame(f.format(name=r['name'])) for f in QUERY];assert not prior.intersection(r['queries'])
 support={public.norm(f) for rows in base.values() for r in rows for f in r['support']};query={public.norm(f) for rows in base.values() for r in rows for f in r['queries']};assert not support&query
 choices={}
 for ln in raw.splitlines():
  if not ln.strip():continue
  r=json.loads(ln);q=r.get('user','');a=r.get('assistant','');subject=r.get('subject')
  if r.get('source')!='zeref-lessons-006' or r.get('split')!='train' or not subject or not (4<=len(q.split())<=28 and 4<=len(a.split())<=32):continue
  if not isinstance(q,str) or not isinstance(a,str):continue
  tokens=set(public.norm(q+' '+a).split());normq=public.norm(q)
  if tokens.intersection(topics|{'cory','password','token','secret'}) or sha(normq.encode()) in held or public.norm(public.frame(q)) in support|query:continue
  h=sha(ln)
  choices.setdefault(subject,[]).append((sha((str(SEED)+':'+h).encode()),h,r))
 anchors=[];seen=set()
 for subject in sorted(choices):
  for _,h,r in sorted(choices[subject],key=lambda x:x[:2]):
   q=public.norm(r['user'])
   if q in seen:continue
   anchors.append({'row_sha256':h,'subject':subject,'user':r['user'],'assistant':r['assistant']});seen.add(q);break
 assert len(anchors)>=20
 return {'schema':'zeref-c139-native-tangent-guard/v1','pin':PIN,'seed':SEED,'corpus_sha256':CORPUS_SHA,'oracle_sha256':ORACLE_SHA,'source_sha256':public.SOURCE_SHA,'game_sha256':public.GAME_SHA,'acquire_attempts':ACQUIRE,'interference_attempts':WASH,'lr':LR,'anchor_lambda':KL_LAMBDA,'mean_anchor_kl_limit':MEAN_KL_LIMIT,'row_anchor_kl_limit':ROW_KL_LIMIT,'backtrack_scales':[2.**(-i) for i in range(13)],'spectral_energy_fraction':.999,'rank_relative_tolerance':1e-6,'primary':'whole_block_tangent','projection':'actual Adam displacement projected into finite KL halfspaces; FFN comparisons use same whole-block absolute trust budget; spectral FFN preprojects train-anchor activation basis','old_replay_beta':.5,'game_anchor_count':6,'acquisition_radius':.25,'interference_radius':.5,'teacher':False,'retrieval':False,'production_routed':False,'decision':'primary whole-block tangent acquisition nonzero; retained old exact and new wash-only exact intersections >=80% of acquired, no new control hits; general A/B <=1.005 x baseline for route proposal, not gate bypass; all rank/energy calculations train anchors only','plan':base,'public_train_anchors':anchors}

def run(a,locked):
 import torch
 from zeref_c139_interior import retract, finite_step, balance_loss
 interior=getattr(a,"interior",False)
 from torch.nn import functional as F
 import zeref_c139_fact_retention_guard as core
 from zeref_educational_screen import verify_mix_rows
 from zeref_self_study_training import validate_self_study_row
 from rawrphos.inference.engine import Engine
 from rawrphos.training.checkpoint import parameter_hash,hash_file
 from scripts import zeref_continuation_006 as tr
 from scripts.rawrphos_chat_eval import PAIRS
 from scripts.zeref_heldout_b import PAIRS_B
 torch.set_num_threads(4);torch.use_deterministic_algorithms(True);torch.manual_seed(SEED);random.seed(SEED)
 src={sha(l):json.loads(l) for l in a.source.read_bytes().splitlines() if l.strip()};rows=locked['plan'];allrows=sum(rows.values(),[]);screen=[]
 for r in allrows:
  original=src[r['source_row_sha256']];assert validate_self_study_row(original)
  for q in r['support']:screen.append(dict(original,user=q.removeprefix('user: ').removesuffix('\nassistant:')))
 for r in locked['public_train_anchors']:screen.append({'source':'zeref-lessons-006','split':'train','user':r['user'],'assistant':r['assistant']})
 verify_mix_rows(screen)
 manifest,game_sha,frames=tr.inspect_source();assert game_sha==public.GAME_SHA and hash_file(tr.IN/'native-evidence-manifest.json')==public.GAME_MAN_SHA
 training=[r for r in frames if r['episode']<3];heldout=[r for r in frames if r['episode']==3];assert len(training)==42 and len(heldout)==14
 games=[training[i] for i in [0,7,14,21,28,35]];assert len(games)==6
 e=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN);m=e.model;tok=e.tokenizer;m.eval();m.requires_grad_(False);layer=m.blocks[-1].ffn[2];w=layer.weight;block_params=list(m.blocks[-1].parameters());initial=core.linear(block_params);base=w.detach().clone();ffn_initial=core.linear([w]);full=parameter_hash(m);assert m.parameter_count()==49994832 and isinstance(layer,torch.nn.Linear)
 old=[core.capture(e,q,r['answer']) for r in rows['taught'] for q in r['support']];new=[core.capture(e,q,r['answer']) for r in rows['wash'] for q in r['support']]
 anchors=[core.capture(e,public.frame(r['user']),' '+r['assistant']) for r in locked['public_train_anchors']]+[core.capture(e,tr.prompt(r),'ACTION: '+r['action']) for r in games]
 for r in anchors:r['teacher_logp']=F.log_softmax(r['actual'].float(),dim=-1)
 # Last FFN input is invariant: all upstream parameters and its bias are frozen.
 # Capture every valid anchor token, before the existing final linear projection.
 @torch.no_grad()
 def activations(rs):
  values=[]
  for r in rs:
   seen=[];hook=layer.register_forward_pre_hook(lambda mod,args:seen.append(args[0].detach().clone()))
   try:core.logits(m,core.batchify([r]))
   finally:hook.remove()
   assert len(seen)==1;values.append(seen[0][0,:r['length']].double())
  return torch.cat(values,dim=0)
 X=activations(anchors);source_X=activations(old);_,sing,Vh=torch.linalg.svd(X,full_matrices=False)
 energy=sing.square();total_energy=float(energy.sum());assert total_energy>0
 rank=int((sing>sing[0]*1e-6).sum());assert rank>0
 k_energy=int(torch.searchsorted(energy.cumsum(0),energy.sum()*.999).item()+1);k_energy=min(rank,k_energy)
 bases={'plain':None,'nullspace':Vh[:rank].float().contiguous(),'spectral_tail':Vh[:k_energy].float().contiguous()}
 def project(delta,basis):
  return delta if basis is None else delta-(delta@basis.T)@basis
 rank_receipt={'anchor_valid_tokens':X.shape[0],'ffn_hidden':X.shape[1],'projection_params':w.numel(),'block_params':sum(p.numel() for p in block_params),'ffn_weight_norm':float(ffn_initial.norm()),'block_parameter_norm':float(initial.norm()),'prior_ffn_acquisition_cap':min(20.,.25*float(ffn_initial.norm())),'same_block_acquisition_cap':min(20.,.25*float(initial.norm())),'numerical_rank':rank,'rank_relative_tolerance':1e-6,'spectral_rank':k_energy,'spectral_captured_energy':float(energy[:k_energy].sum()/energy.sum()),'source_residual_ratios':{name:float(project(source_X.float(),b).norm()/source_X.float().norm()) for name,b in bases.items()}}
 dump(a.out/'activation-subspace.json',rank_receipt);print('TANGENT_RANK',json.dumps(rank_receipt),flush=True)

 if interior:
  for role,examples in (('taught',old),('wash',new)):
   for row,h in zip(examples,[r['source_row_sha256'] for r in rows[role] for _ in r['support']],strict=True):
    row['source_id']=h
 def anchor_batch(rs):
  b=core.batchify(rs);K=b[-1].shape[1];return b,torch.stack([F.pad(r['teacher_logp'],(0,0,0,K-len(r['target']))) for r in rs])
 anchor_all=[anchor_batch(anchors[i:i+8]) for i in range(0,len(anchors),8)]
 def kls(b,p):
  q=F.log_softmax(core.logits(m,b).float(),dim=-1);v=(p.exp()*(p-q)).sum(-1);mask=b[-1]!=-100
  return ((v*mask).sum(-1)/mask.sum(-1)).clamp_min(0)
 @torch.no_grad()
 def guard_stats():
  v=torch.cat([kls(b,p) for b,p in anchor_all]);return float(v.mean()),float(v.max())
 maxerr=0.
 for r in old+new+anchors:
  b=core.batchify([r]);z=core.logits(m,b)[0,:len(r['target'])];maxerr=max(maxerr,float((z-r['actual']).abs().max()));assert torch.allclose(z,r['actual'],rtol=2e-5,atol=2e-4)
 def pairs(x):return [tr.tokens(tok,f'user: {q}\nassistant:',' '+r) for q,r in x]
 chat_a=pairs(PAIRS);chat_b=pairs(PAIRS_B);ret=[tr.tokens(tok,'User: Say hello.\nAssistant: ','Hello.'),tr.tokens(tok,'User: What is two plus two?\nAssistant: ','Four.')];game_held=[tr.tokens(tok,tr.prompt(r),'ACTION: '+r['action']) for r in heldout]
 def measure(stage):
  m.eval();before=parameter_hash(m);native=core.score(e,allrows,stage,a.out);klmax=guard_stats();out=dict(native=native,parameter_sha256=before,ffn_linear_proxy_rms=float((X@(w.detach().double()-base.double()).T).square().mean().sqrt()),block_displacement_norm=float((core.linear(block_params)-initial).norm()),chat_a=tr.pair_nll(m,chat_a),chat_b=tr.pair_nll(m,chat_b),general_retention=tr.nll(m,ret),game_heldout_nll=tr.nll(m,game_held),anchor_kl_mean=klmax[0],anchor_kl_max=klmax[1]);m.eval();assert parameter_hash(m)==before;dump(a.out/(stage+'-measurement.json'),out);print('TANGENT_MEASURE',stage,json.dumps(out),flush=True);return out
 summary=dict(schema=locked['schema'],checkpoint_sha256=PIN,maximum_parameters_updated=sum(p.numel() for p in block_params),full_parameters=m.parameter_count(),plan_sha256=sha(a.locked.read_bytes()),production_changed=False,native_cache_max_error=maxerr,anchor_count=len(anchors),rank_receipt=rank_receipt,baseline=measure('baseline'),interior=interior);dump(a.out/'progress.json',summary)
 r0=min(20.,.25*float(initial.norm()));radius=min(40.,.5*float(initial.norm()))
 def phase(tag,start,train,steps,seed,kind,guard,replay=False,rad=radius):
  # Each arm starts from the identical entire native block, including frozen
  # parameters in the FFN-only diagnostic. Keep the original block budget
  # across arms, rather than deriving a potentially tiny FFN-only radius.
  core.restore(block_params,start);m.requires_grad_(False)
  params=block_params if kind=='whole_block_tangent' else [w]
  for p in params:p.requires_grad_(True)
  original=initial if kind=='whole_block_tangent' else ffn_initial
  basis=bases['spectral_tail'] if kind=='spectral_ffn' else None
  def project_vec(v):return project(v.view_as(w),basis).flatten() if basis is not None else v
  opt=torch.optim.AdamW(params,lr=LR,weight_decay=0);rng=random.Random(seed);logs=[]
  for step in range(1,steps+1):
   idx=rng.sample(range(len(train)),4);oi=rng.sample(range(len(old)),4);ai=rng.sample(range(len(anchors)),4)
   if interior:
    def risk(batch,indices):
     return balance_loss(core.losses(m,core.batchify([batch[i] for i in indices])),[batch[i]['source_id'] for i in indices])
    l=risk(train,idx);ol=risk(old,oi) if replay else l
    ab,p=anchor_batch([anchors[i] for i in ai]);kl=kls(ab,p).mean()
   else:
    l=core.losses(m,core.batchify([train[i] for i in idx])).mean();ol=core.losses(m,core.batchify([old[i] for i in oi])).mean();ab,p=anchor_batch([anchors[i] for i in ai]);kl=kls(ab,p).mean()
   objective=l+(.5*ol if replay else 0.)+(KL_LAMBDA*kl if guard else 0.)
   opt.zero_grad(set_to_none=True);objective.backward();gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));before=core.linear(params);moments=copy.deepcopy(opt.state_dict()) if guard else None;opt.step()
   raw=core.linear(params);proposal=core.cap(original+project_vec(raw-original),original,rad);core.restore(params,before);direction=proposal-before
   tangent=0
   if guard:
    cmean,cmax=guard_stats()
    if cmean>=.8*MEAN_KL_LIMIT or cmax>=.8*ROW_KL_LIMIT:
     vals=torch.cat([kls(b,p) for b,p in anchor_all]);constraints=[]
     if cmean>=.8*MEAN_KL_LIMIT:constraints.append((vals.mean(),MEAN_KL_LIMIT,cmean))
     if cmax>=.8*ROW_KL_LIMIT:constraints.append((vals.max(),ROW_KL_LIMIT,cmax))
     normals=[]
     for i,(v,lim,now) in enumerate(constraints):
      gg=torch.autograd.grad(v,params,retain_graph=i+1<len(constraints),allow_unused=True)
      n=torch.cat([(torch.zeros_like(p) if g is None else g.detach()).flatten() for p,g in zip(params,gg)]);normals.append((project_vec(n),lim,now))
     if interior:direction,tangent=retract(direction,normals)
     for _ in range(0 if interior else 4):
      for normal,lim,now in normals:
       n2=float(normal.square().sum());dot=float((normal*direction).sum());target=max(0.,.5*(lim-now)) if lim-now>1e-5 else -1e-6
       if n2>1e-16 and dot>target:direction=direction-((dot-target)/n2)*normal;tangent+=1
   scale=1.;checks=0;mean=maxrow=None
   if guard:
    scale=0.
    for t in (2.**(-i) for i in range(13)):
     candidate=core.cap(original+project_vec(before+t*direction-original),original,rad);core.restore(params,candidate);checks+=1;mean,maxrow=guard_stats()
     if (finite_step(mean,maxrow,MEAN_KL_LIMIT,ROW_KL_LIMIT) if interior else mean<=MEAN_KL_LIMIT+1e-7 and maxrow<=ROW_KL_LIMIT+1e-7) and float((core.linear(params)-before).norm())>1e-12:scale=t;break
    if scale==0.:core.restore(params,before);opt.load_state_dict(moments)
   else:core.restore(params,proposal)
   actual=float((core.linear(params)-before).norm());logs.append(dict(step=step,scale=scale,checks=checks,tangent_projections=tangent,source_ce=float(l.detach()),old_support_ce=None if interior and train is not old and not replay else float(ol.detach()),anchor_batch_kl=float(kl.detach()),finite_anchor_mean=mean,finite_anchor_max=maxrow,gradient_norm=gn,actual_delta_norm=actual,raw_adam_delta_norm=float((raw-before).norm()),total_displacement_norm=float((core.linear(params)-original).norm())))
   if interior:
    st=next(iter(opt.state.values()),{})
    logs[-1].update(source_ids=[train[i]['source_id'] for i in idx],replay_ids=[old[i]['source_id'] for i in oi] if replay else [],adam_step=int(st.get('step',0)),moment_l2=float(st['exp_avg'].norm()) if st else 0.,variance_l2=float(st['exp_avg_sq'].norm()) if st else 0.)
   if step%32==0:print('TANGENT_UPDATE',tag,json.dumps(logs[-1]),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);return core.linear(block_params),dict(committed=sum(r['actual_delta_norm']>1e-12 for r in logs),attempts=steps,backtrack_checks=sum(r['checks'] for r in logs),tangent_projections=sum(r['tangent_projections'] for r in logs),measurement=measure(tag))
 if not interior:
  plain,summary['scaled_ffn_acquisition']=phase('scaled_ffn_acquisition',initial,old,ACQUIRE,SEED,'plain_ffn',False,rad=r0);del plain;dump(a.out/'progress.json',summary)
  spectral,summary['scaled_spectral_acquisition']=phase('scaled_spectral_acquisition',initial,old,ACQUIRE,SEED,'spectral_ffn',True,rad=r0);del spectral;dump(a.out/'progress.json',summary)
 acquired,summary['whole_block_tangent_acquisition']=phase('whole_block_tangent_acquisition',initial,old,ACQUIRE,SEED,'whole_block_tangent',True,rad=r0);dump(a.out/'progress.json',summary)
 def hits(stage,role):return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
 gained=hits('whole_block_tangent_acquisition','taught')-hits('baseline','taught')
 if gained:
  _,summary['guarded_wash_only']=phase('guarded_wash_only',acquired,new,WASH,SEED+1,'whole_block_tangent',True);dump(a.out/'progress.json',summary)
  _,summary['guarded_matched_replay']=phase('guarded_matched_replay',acquired,new,WASH,SEED+1,'whole_block_tangent',True,replay=True);dump(a.out/'progress.json',summary)
  wash=hits('guarded_wash_only','wash')-hits('baseline','wash');old_kept=hits('guarded_matched_replay','taught')&gained;new_kept=hits('guarded_matched_replay','wash')&wash;control=hits('guarded_matched_replay','control')-hits('baseline','control');mtr=summary['guarded_matched_replay']['measurement'];b=summary['baseline'];semantic=bool(gained and wash and len(old_kept)>=math.ceil(.8*len(gained)) and len(new_kept)>=math.ceil(.8*len(wash)) and not control);general=mtr['chat_a']<=b['chat_a']*1.005 and mtr['chat_b']<=b['chat_b']*1.005
  summary['criteria']=dict(old_gained=len(gained),old_retained=len(old_kept),new_wash_gained=len(wash),new_replay_intersection=len(new_kept),new_control_hits=len(control),semantic_met=semantic,general_chat_met=general,route_proposal_eligible=semantic and general and not interior)
 else:summary['result']='Whole-block tangent acquisition did not yield a new exact old query; no delayed retention claim.'
 core.restore(block_params,initial);summary['restored_parameter_hash']=parameter_hash(m)==full;summary['disk_hash_unchanged']=hash_file(a.checkpoint/'model.safetensors')==PIN;assert summary['restored_parameter_hash'] and summary['disk_hash_unchanged'];dump(a.out/'summary.json',summary);print('TANGENT_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--interior',action='store_true');p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--write-plan',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle)
 if a.write_plan:dump(a.locked,locked)
 else:
  assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)
