"""Native source binding plus train-only anchor rehearsal and adaptive dual pressure.
All updates are disposable; final finite KL limits unchanged, no production routing.
No held-out query or broad A/B score enters gradient or selection.
"""
import argparse, hashlib, json, math, random
from pathlib import Path
import zeref_c139_public_full_trainer_assay as public
import zeref_c139_native_tangent_guard as reference
PIN=public.PIN
SEED=10180139
QUERY=('Explain the meaning of {name} to a student in one sentence.', 'How would you define {name} for someone unfamiliar with the term?')
ACQUIRE=192;WASH=320;LR=.002;MEAN_KL_LIMIT=.025;ROW_KL_LIMIT=.125
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')
def plan(source,corpus,oracle):
 base=reference.plan(source,corpus,oracle)
 for rows in base['plan'].values():
  for r in rows:
   prior=set(r['queries']);r['queries']=[public.frame(f.format(name=r['name'])) for f in QUERY];assert not prior.intersection(r['queries'])
 support={public.norm(f) for rows in base['plan'].values() for r in rows for f in r['support']}
 query={public.norm(f) for rows in base['plan'].values() for r in rows for f in r['queries']}
 assert not support&query
 for key in ('backtrack_scales','spectral_energy_fraction','rank_relative_tolerance'):base.pop(key,None)
 base.update(arms=['joint_ce_fixed_kl','contrastive_fixed_kl','contrastive_dual'],schema='zeref-c139-source-binding-dual/v1',primary='contrastive_dual',projection='none; disposable full final block, source-specific margin and train-only anchor CE+KL, adaptive dual; same absolute trust radius and final finite KL caps',decision='primary >=4/6 fresh exact acquisition; delayed >=80% old/new exact intersections, controls unchanged, final KL <= .025 mean/.125 max, broad A/B <=1.005 parent; no route otherwise',anchor_ce_weight=.25,binding_weight=.5,binding_margin=.5,dual_update_every=8,dual_interior_fraction=.8,dual_gain=20.,dual_cap=100.,fixed_kl_weight=1.,intermediate_kl_policy='shadow only; measure and correct, never promote intermediate states')
 return base

def run(a,locked):
 import torch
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
 e=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN);m=e.model;tok=e.tokenizer;m.eval();m.requires_grad_(False);params=list(m.blocks[-1].parameters());initial=core.linear(params);full=parameter_hash(m);assert m.parameter_count()==49994832
 def examples(source):
  # All mismatched targets are approved source answer strings, never controls
  # or held-out queries. Rotate the wrong topic deterministically.
  result=[]
  for i,r in enumerate(source):
   wrong=source[(i+1)%len(source)]['answer'];assert wrong!=r['answer']
   for q in r['support']:
    result.append((core.capture(e,q,r['answer']),core.capture(e,q,wrong)))
  return result
 old=examples(rows['taught']);new=examples(rows['wash'])
 anchors=[core.capture(e,public.frame(r['user']),' '+r['assistant']) for r in locked['public_train_anchors']]+[core.capture(e,tr.prompt(r),'ACTION: '+r['action']) for r in games]
 for r in anchors:r['teacher_logp']=F.log_softmax(r['actual'].double(),dim=-1)
 def anchor_batch(rs):
  b=core.batchify(rs);K=b[-1].shape[1];return b,torch.stack([F.pad(r['teacher_logp'],(0,0,0,K-len(r['target']))) for r in rs])
 anchor_all=[anchor_batch(anchors[i:i+8]) for i in range(0,len(anchors),8)]
 def kls(b,p):
  q=F.log_softmax(core.logits(m,b).double(),dim=-1);v=(p.exp()*(p-q)).sum(-1);mask=b[-1]!=-100
  return ((v*mask).sum(-1)/mask.sum(-1)).clamp_min(0)
 @torch.no_grad()
 def guard_stats():
  v=torch.cat([kls(b,p) for b,p in anchor_all]);return float(v.mean()),float(v.max())
 maxerr=0.
 for r in [r for pair in old+new for r in pair]+anchors:
  b=core.batchify([r]);z=core.logits(m,b)[0,:len(r['target'])];maxerr=max(maxerr,float((z-r['actual']).abs().max()));assert torch.allclose(z,r['actual'],rtol=2e-5,atol=2e-4)
 def pairs(x):return [tr.tokens(tok,f'user: {q}\nassistant:',' '+r) for q,r in x]
 chat_a=pairs(PAIRS);chat_b=pairs(PAIRS_B);ret=[tr.tokens(tok,'User: Say hello.\nAssistant: ','Hello.'),tr.tokens(tok,'User: What is two plus two?\nAssistant: ','Four.')];game_held=[tr.tokens(tok,tr.prompt(r),'ACTION: '+r['action']) for r in heldout]
 def measure(stage):
  m.eval();before=parameter_hash(m);native=core.score(e,allrows,stage,a.out);klmax=guard_stats();out=dict(native=native,parameter_sha256=before,chat_a=tr.pair_nll(m,chat_a),chat_b=tr.pair_nll(m,chat_b),general_retention=tr.nll(m,ret),game_heldout_nll=tr.nll(m,game_held),anchor_kl_mean=klmax[0],anchor_kl_max=klmax[1]);m.eval();assert parameter_hash(m)==before;dump(a.out/(stage+'-measurement.json'),out);print('BINDING_MEASURE',stage,json.dumps(out),flush=True);return out
 summary=dict(schema=locked['schema'],checkpoint_sha256=PIN,parameters_updated=sum(p.numel() for p in params),full_parameters=m.parameter_count(),plan_sha256=sha(a.locked.read_bytes()),production_changed=False,native_cache_max_error=maxerr,anchor_count=len(anchors),baseline=measure('baseline'));dump(a.out/'progress.json',summary)
 for p in params:p.requires_grad_(True)
 r0=min(20.,.25*float(initial.norm()));radius=min(40.,.5*float(initial.norm()))
 def phase(tag,start,train,steps,seed,adaptive,binding=False,replay=False,rad=radius):
  core.restore(params,start);opt=torch.optim.AdamW(params,lr=LR,weight_decay=0);rng=random.Random(seed);logs=[]
  dual_mean=dual_max=0.
  for step in range(1,steps+1):
   idx=rng.sample(range(len(train)),4);oi=rng.sample(range(len(old)),4);ai=rng.sample(range(len(anchors)),4)
   def source_loss(items):
    pos=core.losses(m,core.batchify([pair[0] for pair in items]))
    neg=core.losses(m,core.batchify([pair[1] for pair in items]))
    margin=F.relu(.5+pos-neg).mean()
    return pos.mean(),margin,float((neg-pos).detach().mean())
   l,margin,gap=source_loss([train[i] for i in idx]);ol,om,og=source_loss([old[i] for i in oi])
   ab,p=anchor_batch([anchors[i] for i in ai]);kv=kls(ab,p);kl=kv.mean();ace=core.losses(m,ab).mean()
   # Full train-only guard statistics inform the dual, not heldout loss.
   # Negative dual slack reduces pressure; positive slack restores it before
   # finite limits, instead of refusing all source steps at the boundary.
   if adaptive and (step==1 or step%8==0):
    cm,cx=guard_stats()
    dual_mean=min(100.,max(0.,dual_mean+20.*(cm-.8*MEAN_KL_LIMIT)/MEAN_KL_LIMIT))
    dual_max=min(100.,max(0.,dual_max+20.*(cx-.8*ROW_KL_LIMIT)/ROW_KL_LIMIT))
   objective=l+(.5*ol if replay else 0.)+.25*ace+(1.+dual_mean)*kl+dual_max*kv.max()
   if binding:objective+=.5*(margin+(.5*om if replay else 0.))
   opt.zero_grad(set_to_none=True);objective.backward();gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));before=core.linear(params);opt.step()
   proposal=core.cap(core.linear(params),initial,rad);core.restore(params,proposal)
   actual=float((core.linear(params)-before).norm())
   vals=None
   if step%8==0 or step==steps:vals=guard_stats()
   logs.append(dict(step=step,source_ce=float(l.detach()),source_margin=float(margin.detach()),source_gap=gap,old_ce=float(ol.detach()),old_margin=float(om.detach()),anchor_ce=float(ace.detach()),anchor_batch_kl=float(kl.detach()),dual_mean=dual_mean,dual_max=dual_max,finite_full_anchor=vals,gradient_norm=gn,actual_delta_norm=actual,total_displacement=float((core.linear(params)-initial).norm())))
   if step%32==0:print('BINDING_UPDATE',tag,json.dumps(logs[-1]),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);return core.linear(params),dict(committed=sum(r['actual_delta_norm']>1e-12 for r in logs),attempts=steps,measurement=measure(tag))
 plain,summary['joint_ce_fixed_kl']=phase('joint_ce_fixed_kl',initial,old,ACQUIRE,SEED,False,rad=r0);del plain;dump(a.out/'progress.json',summary)
 contrast,summary['contrastive_fixed_kl']=phase('contrastive_fixed_kl',initial,old,ACQUIRE,SEED,False,binding=True,rad=r0);del contrast;dump(a.out/'progress.json',summary)
 acquired,summary['contrastive_dual']=phase('contrastive_dual',initial,old,ACQUIRE,SEED,True,binding=True,rad=r0);dump(a.out/'progress.json',summary)
 def hits(stage,role):return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
 gained=hits('contrastive_dual','taught')-hits('baseline','taught')
 if gained:
  _,summary['dual_wash_only']=phase('dual_wash_only',acquired,new,WASH,SEED+1,True,binding=True);dump(a.out/'progress.json',summary)
  _,summary['dual_matched_replay']=phase('dual_matched_replay',acquired,new,WASH,SEED+1,True,binding=True,replay=True);dump(a.out/'progress.json',summary)
  wash=hits('dual_wash_only','wash')-hits('baseline','wash');old_kept=hits('dual_matched_replay','taught')&gained;new_kept=hits('dual_matched_replay','wash')&wash;control=hits('dual_matched_replay','control')-hits('baseline','control');mtr=summary['dual_matched_replay']['measurement'];b=summary['baseline']
  semantic=bool(len(gained)>=4 and wash and len(old_kept)>=math.ceil(.8*len(gained)) and len(new_kept)>=math.ceil(.8*len(wash)) and not control);general=mtr['chat_a']<=b['chat_a']*1.005 and mtr['chat_b']<=b['chat_b']*1.005
  finite=mtr['anchor_kl_mean']<=MEAN_KL_LIMIT and mtr['anchor_kl_max']<=ROW_KL_LIMIT
  summary['criteria']=dict(old_gained=len(gained),old_retained=len(old_kept),new_wash_gained=len(wash),new_replay_intersection=len(new_kept),new_control_hits=len(control),semantic_met=semantic,general_chat_met=general,finite_anchor_met=finite,route_proposal_eligible=semantic and general and finite)
 else:summary['result']='Primary acquired zero fresh exact facts; delayed retention not tested.'
 core.restore(params,initial);summary['restored_parameter_hash']=parameter_hash(m)==full;summary['disk_hash_unchanged']=hash_file(a.checkpoint/'model.safetensors')==PIN;assert summary['restored_parameter_hash'] and summary['disk_hash_unchanged'];dump(a.out/'summary.json',summary);print('BINDING_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--write-plan',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle)
 if a.write_plan:dump(a.locked,locked)
 else:
  assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)

