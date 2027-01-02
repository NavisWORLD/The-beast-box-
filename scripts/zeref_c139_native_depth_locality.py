"""Native depth-locality assay: distribute the same absolute updates over existing blocks.
Shadow only, no new tensors/layers or production routes. Full native-forward equivalence is required.
"""
import argparse, hashlib, json, math, random
from pathlib import Path
import zeref_c139_public_full_trainer_assay as public
import zeref_c139_source_binding_dual as reference
PIN=public.PIN; SEED=10180139
QUERY=('Suppose a student asks about {name}. State its definition.', 'What is the meaning of the term {name}, in your own words?')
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
 for key in ('binding_weight','binding_margin','dual_update_every','dual_interior_fraction','dual_gain','dual_cap','projection'):base.pop(key,None)
 base.update(schema='zeref-c139-native-depth-locality/v1',primary='last4_joint',arms=['last1_joint','last4_joint'],trainable_native_blocks=[1,4],lr_rule='0.002*sqrt(last1_parameter_count/active_parameter_count)',radius_rule='same absolute min(20,.25*last1_original_norm) acquisition, min(40,.5*last1_original_norm) interference',cache='capture full native forward entering last four existing blocks; replay exact native block and state transitions, Hebbian and norm, verify logits before training',decision='primary >=4/6 fresh old acquisition; delayed >=80% exact acquired old/new intersections, controls unchanged; final finite KL <=.025/.125 and A/B <=1.005 parent; no route otherwise')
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
 e=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN);m=e.model;tok=e.tokenizer;m.eval();m.requires_grad_(False)
 tail=m.blocks[-4:];params=[p for block in tail for p in block.parameters()];last=list(tail[-1].parameters());initial=core.linear(params);last_initial=core.linear(last);full=parameter_hash(m);assert m.parameter_count()==49994832 and len(m.blocks)==46
 @torch.no_grad()
 def capture(prompt,answer):
  prefix=tok.encode(prompt,add_bos=True);target=tok.encode(answer,add_eos=True);ids=torch.tensor([prefix+target[:-1]]);seen=[]
  hook=tail[0].register_forward_pre_hook(lambda mod,args:seen.append(tuple(x.detach().clone() for x in args[:3])))
  try:actual=m(ids)['logits'][0,len(prefix)-1:len(prefix)-1+len(target)].detach()
  finally:hook.remove()
  assert len(seen)==1
  h,state,mask=seen[0]
  return dict(h=h[0],s=state[0],length=ids.shape[1],start=len(prefix)-1,target=torch.tensor(target),actual=actual)
 def tail_logits(b):
  h,state,mask,pos,y=b
  for block in tail:h,state,*_=block(h,state,mask)
  h,*_=m.hebbian(h)
  return m.norm(h[torch.arange(len(pos))[:,None],pos])@m.token.weight.T
 def losses(b):
  y=b[-1];z=tail_logits(b)
  ll=F.cross_entropy(z.transpose(1,2),y,ignore_index=-100,reduction='none')
  return ll.sum(1)/(y!=-100).sum(1)
 old=[capture(q,r['answer']) for r in rows['taught'] for q in r['support']]
 new=[capture(q,r['answer']) for r in rows['wash'] for q in r['support']]
 anchors=[capture(public.frame(r['user']),' '+r['assistant']) for r in locked['public_train_anchors']]+[capture(tr.prompt(r),'ACTION: '+r['action']) for r in games]
 for r in anchors:r['teacher_logp']=F.log_softmax(r['actual'].double(),dim=-1)
 def anchor_batch(rs):
  b=core.batchify(rs);K=b[-1].shape[1];return b,torch.stack([F.pad(r['teacher_logp'],(0,0,0,K-len(r['target']))) for r in rs])
 anchor_all=[anchor_batch(anchors[i:i+8]) for i in range(0,len(anchors),8)]
 def kls(b,p):
  q=F.log_softmax(tail_logits(b).double(),dim=-1);v=(p.exp()*(p-q)).sum(-1);mask=b[-1]!=-100
  return ((v*mask).sum(-1)/mask.sum(-1)).clamp_min(0)
 @torch.no_grad()
 def guard_stats():
  v=torch.cat([kls(b,p) for b,p in anchor_all]);return float(v.mean()),float(v.max())
 maxerr=0.
 for r in old+new+anchors:
  b=core.batchify([r]);z=tail_logits(b)[0,:len(r['target'])];maxerr=max(maxerr,float((z-r['actual']).abs().max()));assert torch.allclose(z,r['actual'],rtol=2e-5,atol=2e-4)
 def pairs(x):return [tr.tokens(tok,f'user: {q}\nassistant:',' '+r) for q,r in x]
 chat_a=pairs(PAIRS);chat_b=pairs(PAIRS_B);ret=[tr.tokens(tok,'User: Say hello.\nAssistant: ','Hello.'),tr.tokens(tok,'User: What is two plus two?\nAssistant: ','Four.')];game_held=[tr.tokens(tok,tr.prompt(r),'ACTION: '+r['action']) for r in heldout]
 def measure(stage):
  m.eval();before=parameter_hash(m);native=core.score(e,allrows,stage,a.out);klmax=guard_stats();out=dict(native=native,parameter_sha256=before,chat_a=tr.pair_nll(m,chat_a),chat_b=tr.pair_nll(m,chat_b),general_retention=tr.nll(m,ret),game_heldout_nll=tr.nll(m,game_held),anchor_kl_mean=klmax[0],anchor_kl_max=klmax[1]);m.eval();assert parameter_hash(m)==before;dump(a.out/(stage+'-measurement.json'),out);print('DEPTH_MEASURE',stage,json.dumps(out),flush=True);return out
 summary=dict(schema=locked['schema'],checkpoint_sha256=PIN,maximum_parameters_updated=sum(p.numel() for p in params),last1_parameters=sum(p.numel() for p in last),full_parameters=m.parameter_count(),plan_sha256=sha(a.locked.read_bytes()),production_changed=False,native_cache_max_error=maxerr,anchor_count=len(anchors),baseline=measure('baseline'));dump(a.out/'progress.json',summary)
 r0=min(20.,.25*float(last_initial.norm()));radius=min(40.,.5*float(last_initial.norm()))
 def phase(tag,start,train,steps,seed,depth,replay=False,rad=radius):
  core.restore(params,start);m.requires_grad_(False)
  active=last if depth==1 else params
  for p in active:p.requires_grad_(True)
  lr=LR*math.sqrt(sum(p.numel() for p in last)/sum(p.numel() for p in active))
  opt=torch.optim.AdamW(active,lr=lr,weight_decay=0);rng=random.Random(seed);logs=[]
  for step in range(1,steps+1):
   idx=rng.sample(range(len(train)),4);oi=rng.sample(range(len(old)),4);ai=rng.sample(range(len(anchors)),4)
   l=losses(core.batchify([train[i] for i in idx])).mean();ol=losses(core.batchify([old[i] for i in oi])).mean()
   ab,p=anchor_batch([anchors[i] for i in ai]);kv=kls(ab,p);kl=kv.mean();ace=losses(ab).mean()
   objective=l+(.5*ol if replay else 0.)+.25*ace+kl
   opt.zero_grad(set_to_none=True);objective.backward();gn=float(torch.nn.utils.clip_grad_norm_(active,1.,error_if_nonfinite=True));before=core.linear(params);opt.step()
   raw=core.linear(params);proposal=core.cap(raw,initial,rad);core.restore(params,proposal)
   actual=float((core.linear(params)-before).norm())
   vals=guard_stats() if step%8==0 or step==steps else None
   logs.append(dict(step=step,source_ce=float(l.detach()),old_ce=float(ol.detach()),anchor_ce=float(ace.detach()),anchor_batch_kl=float(kl.detach()),finite_full_anchor=vals,gradient_norm=gn,actual_delta_norm=actual,raw_delta_norm=float((raw-before).norm()),total_displacement=float((core.linear(params)-initial).norm())))
   if step%32==0:print('DEPTH_UPDATE',tag,json.dumps(logs[-1]),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);return core.linear(params),dict(committed=sum(r['actual_delta_norm']>1e-12 for r in logs),attempts=steps,active_parameters=sum(p.numel() for p in active),lr=lr,measurement=measure(tag))
 control,summary['last1_joint']=phase('last1_joint',initial,old,ACQUIRE,SEED,1,rad=r0);del control;dump(a.out/'progress.json',summary)
 acquired,summary['last4_joint']=phase('last4_joint',initial,old,ACQUIRE,SEED,4,rad=r0);dump(a.out/'progress.json',summary)
 def hits(stage,role):return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
 gained=hits('last4_joint','taught')-hits('baseline','taught')
 if gained:
  _,summary['last4_wash_only']=phase('last4_wash_only',acquired,new,WASH,SEED+1,4);dump(a.out/'progress.json',summary)
  _,summary['last4_matched_replay']=phase('last4_matched_replay',acquired,new,WASH,SEED+1,4,replay=True);dump(a.out/'progress.json',summary)
  wash=hits('last4_wash_only','wash')-hits('baseline','wash');old_kept=hits('last4_matched_replay','taught')&gained;new_kept=hits('last4_matched_replay','wash')&wash;control=hits('last4_matched_replay','control')-hits('baseline','control');mtr=summary['last4_matched_replay']['measurement'];b=summary['baseline']
  semantic=bool(len(gained)>=4 and wash and len(old_kept)>=math.ceil(.8*len(gained)) and len(new_kept)>=math.ceil(.8*len(wash)) and not control);general=mtr['chat_a']<=b['chat_a']*1.005 and mtr['chat_b']<=b['chat_b']*1.005
  finite=mtr['anchor_kl_mean']<=MEAN_KL_LIMIT and mtr['anchor_kl_max']<=ROW_KL_LIMIT
  summary['criteria']=dict(old_gained=len(gained),old_retained=len(old_kept),new_wash_gained=len(wash),new_replay_intersection=len(new_kept),new_control_hits=len(control),semantic_met=semantic,general_chat_met=general,finite_anchor_met=finite,route_proposal_eligible=semantic and general and finite)
 else:summary['result']='Primary acquired zero fresh exact facts; delayed retention not tested.'
 core.restore(params,initial);summary['restored_parameter_hash']=parameter_hash(m)==full;summary['disk_hash_unchanged']=hash_file(a.checkpoint/'model.safetensors')==PIN;assert summary['restored_parameter_hash'] and summary['disk_hash_unchanged'];dump(a.out/'summary.json',summary);print('DEPTH_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--write-plan',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle)
 if a.write_plan:dump(a.locked,locked)
 else:
  assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)


