"""CST Native Retention Consolidation Layer: acquire, matched replay, protected repair.
Shadow only, no new tensors/layers or production routes. Full native-forward equivalence is required.
"""
import argparse, hashlib, json, math, random
from pathlib import Path
import zeref_c139_public_full_trainer_assay as public
import zeref_c139_native_depth_locality as reference
from zeref_native_retention_consolidation import RetentionConsolidationLayer
from zeref_c139_interior import balance_loss
PIN=public.PIN; SEED=10180139
QUERY=('Suppose a student asks about {name}. State its definition.', 'What is the meaning of the term {name}, in your own words?')
ACQUIRE=192;WASH=320;LR=.002;MEAN_KL_LIMIT=.025;ROW_KL_LIMIT=.125
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')
def plan(source,corpus,oracle):
 base=reference.plan(source,corpus,oracle)
 # Reuse the locked primary queries to compare with the actual depth result.
 # A separate fresh paraphrase panel tests transfer, not independent sources.
 import copy
 second=copy.deepcopy(base['plan'])
 for rows in second.values():
  for r in rows:r['queries']=[public.frame(f.format(name=r['name'])) for f in ('A glossary entry for {name} should explain what?', 'Give a factual one-sentence explanation of the word {name}.')]
 train={public.norm(q) for rows in base['plan'].values() for r in rows for q in r['support']}
 probe={public.norm(q) for rows in second.values() for r in rows for q in r['queries']}
 primary={public.norm(q) for rows in base['plan'].values() for r in rows for q in r['queries']}
 assert not train&probe and not primary&probe
 base.update(schema='cst-native-retention-consolidation/v1',primary='matched_replay_then_consolidate',arms=['last4_joint','last4_wash_only','last4_matched_replay','retention_consolidation'],repair_attempts=96,repair_lr=.00025,source_margin=.10,repair_rule='verified #1734 inward retraction and finite actual source guard; freeze training-only per-source support CE reference at acquired matched state; full anchor KL repair monotone mean+.25*max; no heldout selection or routing',teacher_connected=False,second_paraphrase_panel=second,decision='both panels exact query and whole-fact old/new intersections >=80%, nonempty denominators, controls0; final broad A/B<=1.005 parent, final finite KL .025/.125; no route if any fail')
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
 src={sha(l):json.loads(l) for l in a.source.read_bytes().splitlines() if l.strip()};rows=locked['plan'];allrows=sum(rows.values(),[]);secondary=sum(locked['second_paraphrase_panel'].values(),[]);screen=[]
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
  m.eval();before=parameter_hash(m);native=core.score(e,allrows,stage,a.out);secondary_native=core.score(e,secondary,stage+'-second',a.out);klmax=guard_stats();out=dict(native=native,secondary_native=secondary_native,parameter_sha256=before,chat_a=tr.pair_nll(m,chat_a),chat_b=tr.pair_nll(m,chat_b),general_retention=tr.nll(m,ret),game_heldout_nll=tr.nll(m,game_held),anchor_kl_mean=klmax[0],anchor_kl_max=klmax[1]);m.eval();assert parameter_hash(m)==before;dump(a.out/(stage+'-measurement.json'),out);print('CONSOLIDATE_MEASURE',stage,json.dumps(out),flush=True);return out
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
   if step%32==0:print('CONSOLIDATE_UPDATE',tag,json.dumps(logs[-1]),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);return core.linear(params),dict(committed=sum(r['actual_delta_norm']>1e-12 for r in logs),attempts=steps,active_parameters=sum(p.numel() for p in active),lr=lr,measurement=measure(tag))
 acquired,summary['last4_joint']=phase('last4_joint',initial,old,ACQUIRE,SEED,4,rad=r0);dump(a.out/'progress.json',summary)
 def hits(stage,role):return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
 gained=hits('last4_joint','taught')-hits('baseline','taught')
 if gained:
  _,summary['last4_wash_only']=phase('last4_wash_only',acquired,new,WASH,SEED+1,4);dump(a.out/'progress.json',summary)
  replay_state,summary['last4_matched_replay']=phase('last4_matched_replay',acquired,new,WASH,SEED+1,4,replay=True);dump(a.out/'progress.json',summary)
  core.restore(params,replay_state)
  m.requires_grad_(False)
  for p in params:p.requires_grad_(True)
  labels=[r['name'] for role in ('taught','wash') for r in rows[role] for q in r['support']]
  source_rows=old+new;assert len(labels)==len(source_rows)
  grouped=[(name,[i for i,k in enumerate(labels) if k==name]) for name in sorted(set(labels))]
  source_batches=[(name,core.batchify([source_rows[i] for i in ids])) for name,ids in grouped]
  def per_source():return torch.stack([losses(b).mean() for _,b in source_batches]).double()
  opt=torch.optim.AdamW(params,lr=.00025,weight_decay=0)
  layer=RetentionConsolidationLayer(params,opt,core.linear,core.restore,core.cap,initial,radius,per_source,guard_stats,source_margin=.10)
  dump(a.out/'source-reference.json',dict(source_names=[n for n,_ in grouped],source_ce=layer.reference.tolist(),margin=.10,anchor_at_start=guard_stats()))
  logs=[];rng=random.Random(SEED+2)
  for step in range(1,97):
   vals=torch.cat([kls(b,p) for b,p in anchor_all])
   ab,p=anchor_batch([anchors[i] for i in rng.sample(range(len(anchors)),4)])
   # The existing approved train-anchor labels and the teacher-OFF
   # parent distribution guide repair. No heldout probes in this loss.
   src=per_source();objective=vals.mean()+.25*vals.max()+.10*losses(ab).mean()+.25*balance_loss(src,[n for n,_ in grouped])
   receipt=layer.step(objective);receipt['step']=step;logs.append(receipt)
   if step%8==0:print('CONSOLIDATE_REPAIR',json.dumps(receipt),flush=True)
  dump(a.out/'retention-consolidation-updates.json',logs)
  summary['retention_consolidation']=dict(committed=sum(r['accepted'] for r in logs),attempts=len(logs),measurement=measure('retention_consolidation'))
  def panel_result(suffix,panel):
   def extract(stage,role):
    name=stage+suffix+'-native.json'
    return {r['prompt'] for r in json.loads((a.out/name).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
   out={}
   for role,reference_stage in (('taught','last4_joint'),('wash','last4_wash_only')):
    baseline=extract('baseline',role);ref=extract(reference_stage,role)-baseline;after=extract('retention_consolidation',role)-baseline
    def whole(h):return {r['name'] for r in panel[role] if set(r['queries'])<=h}
    facts,kept=whole(ref),whole(after)
    out[role]=dict(acquired_queries=len(ref),kept_queries=len(ref&after),acquired_facts=len(facts),kept_facts=len(facts&kept),meets_80=bool(ref and facts and 5*len(ref&after)>=4*len(ref) and 5*len(facts&kept)>=4*len(facts)))
   ctrl=extract('retention_consolidation','control')-extract('baseline','control')
   out['additional_control_hits']=len(ctrl);out['semantic_met']=all(out[r]['meets_80'] for r in ('taught','wash')) and not ctrl
   return out
  panels=[panel_result('',rows),panel_result('-second',locked['second_paraphrase_panel'])]
  mtr=summary['retention_consolidation']['measurement'];b=summary['baseline']
  general=mtr['chat_a']<=b['chat_a']*1.005 and mtr['chat_b']<=b['chat_b']*1.005
  finite=mtr['anchor_kl_mean']<=MEAN_KL_LIMIT and mtr['anchor_kl_max']<=ROW_KL_LIMIT
  semantic=all(p['semantic_met'] for p in panels)
  summary['criteria']=dict(panels=panels,semantic_met=semantic,general_chat_met=general,finite_anchor_met=finite,route_proposal_eligible=semantic and general and finite)
 else:summary['result']='No acquisition; consolidation not tested.'
 core.restore(params,initial);summary['restored_parameter_hash']=parameter_hash(m)==full;summary['disk_hash_unchanged']=hash_file(a.checkpoint/'model.safetensors')==PIN;assert summary['restored_parameter_hash'] and summary['disk_hash_unchanged'];dump(a.out/'summary.json',summary);print('CONSOLIDATE_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--write-plan',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--out',type=Path);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle)
 if a.write_plan:dump(a.locked,locked)
 else:
  assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)



