"""C140 explicit residual memory-assisted native generation shadow.
No answer text/IDs, prompt lookup, teacher or retrieval at inference. Dense learned
state remains separate from frozen base tensors; alpha=0 is independent base.
"""
import argparse, hashlib, json, math, random
from pathlib import Path
import zeref_c139_native_retention_consolidation as reference
import zeref_c139_public_full_trainer_assay as public
PIN='d7ae865be44169a1a4b5e483d3a57e994b0f4edd14bf401b496b873fa2797856'
SEED=1402027;ACQUIRE=192;WASH=320
QUERY=('Tell a beginner the meaning of {name} in one short sentence.','What does the term {name} refer to in ordinary usage?')
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def plan(source,corpus,oracle):
 base=reference.plan(source,corpus,oracle)
 for rows in base['plan'].values():
  for r in rows:r['queries']=[public.frame(f.format(name=r['name'])) for f in QUERY]
 support={public.norm(q) for rows in base['plan'].values() for r in rows for q in r['support']}
 queries={public.norm(q) for rows in base['plan'].values() for r in rows for q in r['queries']}
 assert not support&queries
 base.pop('second_paraphrase_panel',None)
 base.update(schema='cst-folded-association-c140/v1',pin=PIN,seed=SEED,primary='dense_native_read',arms=['alpha_zero','shuffled_targets','matched_source','wash_only','matched_replay'],acquire_attempts=ACQUIRE,interference_attempts=WASH,lr=.02,alpha=1.,gate_threshold=.5,matrix_frobenius_cap=8.,gate_norm_cap=16.,decision='memory-assisted native exact query and both-form fact intersections >=80% old/new, no added control hits; broad A/B <=1.005 alpha0; guest denied, zero exact, source hash chain and cold reload verified. Explicit memory-on scores are not weight-only recall. No production route.')
 return base
def run(a,locked):
 import torch
 import torch.nn.functional as F
 from rawrphos.inference.engine import Engine
 from rawrphos.training.checkpoint import parameter_hash,hash_file
 from beastbox.zeref_folded_association_read import FoldedAssociationRead,components
 from zeref_educational_screen import verify_mix_rows
 from zeref_self_study_training import validate_self_study_row
 from scripts import zeref_continuation_006 as tr
 from scripts.rawrphos_chat_eval import PAIRS
 from scripts.zeref_heldout_b import PAIRS_B
 torch.set_num_threads(4);torch.use_deterministic_algorithms(True);torch.manual_seed(SEED)
 src={sha(l):json.loads(l) for l in a.source.read_bytes().splitlines() if l.strip()};rows=locked['plan'];allrows=sum(rows.values(),[]);screen=[]
 for r in allrows:
  original=src[r['source_row_sha256']];assert validate_self_study_row(original)
  for q in r['support']:screen.append(dict(original,user=q.removeprefix('user: ').removesuffix('\nassistant:')))
 for r in locked['public_train_anchors']:screen.append({'source':'zeref-lessons-006','split':'train','user':r['user'],'assistant':r['assistant']})
 verify_mix_rows(screen)
 manifest,game_sha,frames=tr.inspect_source();assert game_sha==public.GAME_SHA and hash_file(tr.IN/'native-evidence-manifest.json')==public.GAME_MAN_SHA
 training=[r for r in frames if r['episode']<3];heldout=[r for r in frames if r['episode']==3];assert len(training)==42 and len(heldout)==14
 games=[training[i] for i in [0,7,14,21,28,35]]
 e=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN);m=e.model;tok=e.tokenizer;m.eval();m.requires_grad_(False);full=parameter_hash(m);d=m.token.weight.shape[1]
 @torch.no_grad()
 def capture(prompt,answer):
  prefix=tok.encode(prompt,add_bos=True);target=tok.encode(answer,add_eos=True);ids=torch.tensor([prefix+target[:-1]]);seen=[]
  hook=m.hebbian.register_forward_hook(lambda mod,args,o:seen.append(o[0].detach().clone()))
  try:actual=m(ids)['logits'][0,len(prefix)-1:len(prefix)-1+len(target)].detach()
  finally:hook.remove()
  assert len(seen)==1
  h=seen[0][0,len(prefix)-1:len(prefix)-1+len(target)]
  assert torch.allclose(m.norm(h)@m.token.weight.T,actual,rtol=2e-5,atol=2e-4)
  return h,torch.tensor(target),actual
 def examples(source):
  result=[]
  for i,r in enumerate(source):
   wrong=tok.encode(source[(i+1)%len(source)]['answer'],add_eos=True)
   for q in r['support']:
    h,y,z=capture(q,r['answer']);w=torch.tensor([wrong[j%len(wrong)] for j in range(len(y))])
    result.append((h,y,z,w,r['name']))
  return result
 old=examples(rows['taught']);new=examples(rows['wash'])
 anchors=[capture(public.frame(r['user']),' '+r['assistant']) for r in locked['public_train_anchors']]+[capture(tr.prompt(r),'ACTION: '+r['action']) for r in games]
 broad_a=[capture(public.frame(q),' '+x) for q,x in PAIRS];broad_b=[capture(public.frame(q),' '+x) for q,x in PAIRS_B];game_held=[capture(tr.prompt(r),'ACTION: '+r['action']) for r in heldout]
 digest=sha(a.locked.read_bytes())
 def init():return [torch.nn.Parameter(torch.zeros(d,d)),torch.nn.Parameter(torch.zeros(d)),torch.nn.Parameter(torch.tensor(0.))]
 def read(params,alpha=1.,scope='owner'):
  return FoldedAssociationRead(torch.zeros(1,d),scope,'TAUGHT',digest,matrix=params[0],gate_vector=params[1],gate_bias=params[2],alpha=alpha)
 zero=init();zero_read=read(zero,0.)
 h=anchors[0][0][None];assert zero_read.apply(h) is h
 try:read(zero,0.,'guest').apply(h);raise AssertionError('guest read')
 except ValueError:pass
 def batch(rs):return tuple(torch.cat([r[k] for r in rs]) for k in range(3))
 def forward(h,params,alpha=1.,hard=True):
  r,p=components(h,*params,alpha=alpha,hard=hard);return m.norm(h+r)@m.token.weight.T,p
 @torch.no_grad()
 def broad(rs,params,alpha):
  # Post-Hebbian residual acts only on the selected last state before logits;
  # vectorized per-target native states equal its teacher-forced causal read.
  ce=[];active=[]
  for h,y,z in rs:
   pred,p=forward(h,params,alpha);ce.append(float(F.cross_entropy(pred,y)));active.extend(((p>=.5) & (alpha>0)).tolist())
  return dict(nll=sum(ce)/len(ce),gate_active=sum(active),tokens=len(active))
 def measure(stage,params,alpha):
  native=read(params,alpha)
  vals=[]
  for row in allrows:
   for index,q in enumerate(row['queries']):
    reply=e.complete(q,temperature=0,seed=SEED,max_tokens=24,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=native)
    vals.append(dict(role=row['role'],name=row['name'],form=index,prompt=q,answer=row['answer'],reply_verbatim=reply,exact=public.norm(reply)==public.norm(row['answer'])))
  counts={role:dict(exact=sum(r['exact'] for r in vals if r['role']==role),planned=sum(r['role']==role for r in vals)) for role in rows}
  out=dict(native=counts,chat_a=broad(broad_a,params,alpha),chat_b=broad(broad_b,params,alpha),game=broad(game_held,params,alpha),base_hash=parameter_hash(m),memory_assisted=alpha>0)
  assert out['base_hash']==full
  dump(a.out/(stage+'-native.json'),vals);dump(a.out/(stage+'-measurement.json'),out);print('FOLDED_MEASURE',stage,json.dumps(out),flush=True);return out
 @torch.no_grad()
 def cold(params,tag,head):
  path=a.out/(tag+'-memory.pt');torch.save([p.detach() for p in params],path);dhash=hash_file(path);loaded=torch.load(path,weights_only=True)
  assert all(torch.equal(x.detach(),y) for x,y in zip(params,loaded))
  receipt=dict(memory_sha256=dhash,chain_head=head,checkpoint_sha256=PIN,support_sha256=digest,shape=[list(x.shape) for x in loaded])
  dump(a.out/(tag+'-memory-receipt.json'),receipt)
  path.unlink() # preserve receipts only, never upload shadow memory weights
  return [torch.nn.Parameter(x) for x in loaded],receipt
 def phase(tag,start,train,steps,seed,replay=False,shuffled=False,parent_head=None):
  params=[torch.nn.Parameter(x.detach().clone()) for x in start];opt=torch.optim.AdamW(params,lr=.02,weight_decay=0);rng=random.Random(seed);logs=[]
  root=parent_head or sha((PIN+digest+tag).encode())
  for step in range(1,steps+1):
   sample=rng.sample(train,4)
   if replay:sample+=rng.sample(old,2)
   h,y,z=batch(sample)
   if shuffled:y=torch.cat([r[3] for r in sample])
   nh,ny,nz=batch(rng.sample(anchors,4))
   pred,p=forward(h,params,hard=False);neg,np=forward(nh,params,hard=False)
   ce=F.cross_entropy(pred,y);kl=F.kl_div(neg.log_softmax(-1),nz.softmax(-1),reduction='batchmean')
   gate=F.binary_cross_entropy(p,torch.ones_like(p)) + F.binary_cross_entropy(np,torch.zeros_like(np))
   objective=ce+kl+.25*gate
   opt.zero_grad(set_to_none=True);objective.backward();gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
   with torch.no_grad():
    for x,cap in [(params[0],8.),(params[1],16.)]:x.mul_((cap/x.norm().clamp_min(1e-9)).clamp(max=1.))
    params[2].clamp_(-8,8)
    vector_hash=sha(b''.join(p.detach().numpy().tobytes() for p in params))
   rec=dict(step=step,ce=float(ce.detach()),anchor_kl=float(kl.detach()),gate_loss=float(gate.detach()),gradient_norm=gn,state_sha256=vector_hash)
   root=sha((root+json.dumps(rec,sort_keys=True,separators=(',',':'))).encode());rec['chain_head']=root;logs.append(rec)
   if step%64==0:print('FOLDED_UPDATE',tag,json.dumps(rec),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);params,receipt=cold(params,tag,root)
  return params,dict(measurement=measure(tag,params,1.),receipt=receipt)
 # Alpha=0 and no-memory native Engine emissions must be verbatim equal on
 # all evaluation prompts, not just close hidden states.
 baseline=measure('alpha_zero',zero,0.)
 for row in json.loads((a.out/'alpha_zero-native.json').read_text()):
  real=e.complete(row['prompt'],temperature=0,seed=SEED,max_tokens=24,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None)
  assert real==row['reply_verbatim'],'alpha-zero native divergence'
 summary=dict(schema=locked['schema'],pin=PIN,base_parameters=m.parameter_count(),base_unchanged=True,alpha_zero_exact=True,guest_refused=True,baseline=baseline)
 _,summary['shuffled_targets']=phase('shuffled_targets',zero,old,ACQUIRE,SEED,shuffled=True)
 acquired,summary['matched_source']=phase('matched_source',zero,old,ACQUIRE,SEED)
 def hits(stage,role):return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact']}
 gain=hits('matched_source','taught')-hits('alpha_zero','taught')
 if gain:
  _,summary['wash_only']=phase('wash_only',acquired,new,WASH,SEED+1,parent_head=summary['matched_source']['receipt']['chain_head'])
  _,summary['matched_replay']=phase('matched_replay',acquired,new,WASH,SEED+1,replay=True,parent_head=summary['matched_source']['receipt']['chain_head'])
  out={}
  for role,stage in [('taught','matched_source'),('wash','wash_only')]:
   baseline_hits=hits('alpha_zero',role);ref=hits(stage,role)-baseline_hits;now=hits('matched_replay',role)-baseline_hits
   def facts(h):return {r['name'] for r in rows[role] if set(r['queries'])<=h}
   f0,f1=facts(ref),facts(now)
   out[role]=dict(acquired=len(ref),retained=len(ref&now),facts_acquired=len(f0),facts_retained=len(f0&f1),meets80=bool(ref and f0 and 5*len(ref&now)>=4*len(ref) and 5*len(f0&f1)>=4*len(f0)))
  final=summary['matched_replay']['measurement'];ctrl=hits('matched_replay','control')-hits('alpha_zero','control')
  broad_ok=all(final[k]['nll']<=baseline[k]['nll']*1.005 for k in ('chat_a','chat_b'))
  shuffle=hits('shuffled_targets','taught')-hits('alpha_zero','taught')
  out.update(control_hits=len(ctrl),shuffled_taught_hits=len(shuffle),matched_acquisition_hits=len(gain),broad_ok=broad_ok,semantic_met=all(out[k]['meets80'] for k in ('taught','wash')) and not ctrl and len(gain)>len(shuffle))
  summary['criteria']=out
 else:summary['result']='Residual learned no exact fresh fact; no retention claim.'
 summary.update(base_hash=parameter_hash(m),disk_hash_unchanged=hash_file(a.checkpoint/'model.safetensors')==PIN,production_changed=False,independent_native_weight_recall=False,route_proposal_eligible=False)
 assert summary['base_hash']==full and summary['disk_hash_unchanged']
 dump(a.out/'summary.json',summary);print('FOLDED_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle);assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)
