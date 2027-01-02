"""C140 explicit native-feature selective residual memory shadow.
No answer text/IDs, prompt lookup, teacher or retrieval at inference. Dense learned
state remains separate from frozen base tensors; alpha=0 is independent base.
"""
import argparse, hashlib, json, math, random
from pathlib import Path
import zeref_c140_isolated_association as reference
import zeref_c139_public_full_trainer_assay as public
PIN='d7ae865be44169a1a4b5e483d3a57e994b0f4edd14bf401b496b873fa2797856'
SEED=1402027;ACQUIRE=192;WASH=320
QUERY=('Tell a beginner the meaning of {name} in one short sentence.','What does the term {name} refer to in ordinary usage?')
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,sort_keys=True,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
def plan(source,corpus,oracle):
 base=reference.plan(source,corpus,oracle)
 # Hold source ordering fixed and split the eight previous wash
 # sources into two successive acquisition groups. No answer changes.
 base['plan']['interference']=base['plan']['wash'][4:]
 base['plan']['wash']=base['plan']['wash'][:4]
 for r in base['plan']['interference']:r['role']='interference'
 for r in sum(base['plan'].values(),[]):
  r['secondary_queries']=[public.frame('Could you define '+r['name']+' briefly?'),public.frame('Please give a definition of '+r['name']+'.')]
  assert not set(r['secondary_queries'])&set(r['support'])
 base.update(schema='cst-staged-folded-c140/v1',primary='sequential_source_isolation',arms=['alpha_zero','shuffled_targets','matched_source','new_source','later_source'],activation_controls='alpha0, absent definition scope, no coordinate, guest refused, shuffled, three serial source groups',decoder='existing ContextMemoryRead; native feature of requested single lexical definition scope, immutable older source-local residuals',gate_rule='one explicitly requested lexical term, not incidental prompt tokens; fixed source projector predeclared; freeze old then freeze old+new; no answer tokens at read',decision='old and new acquisition primary and secondary, >=80% actual same-chain intersections after 320 later updates for both; matched beats shuffled, controls 0, broad A/B <=1.005 alpha0; source-local memory only')
 return base
def run(a,locked):
 import torch
 import torch.nn.functional as F
 from rawrphos.inference.engine import Engine
 from rawrphos.training.checkpoint import parameter_hash,hash_file
 from beastbox.zeref_isolated_association_read import IsolatedAssociationRead,compile_memory,residual
 from beastbox.zeref_staged_association_read import requested_definition,select_requested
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
  return h,torch.tensor(target),actual,prompt
 def examples(source):
  result=[]
  for i,r in enumerate(source):
   wrong=tok.encode(source[(i+1)%len(source)]['answer'],add_eos=True)
   for q in r['support']:
    h,y,z,prompt=capture(q,r['answer']);w=torch.tensor([wrong[j%len(wrong)] for j in range(len(y))])
    result.append((h,y,z,w,r['name'],prompt))
  return result
 old=examples(rows['taught']);new=examples(rows['wash']);later=examples(rows['interference'])
 anchors=[capture(public.frame(r['user']),' '+r['assistant']) for r in locked['public_train_anchors']]+[capture(tr.prompt(r),'ACTION: '+r['action']) for r in games]
 broad_a=[capture(public.frame(q),' '+x) for q,x in PAIRS];broad_b=[capture(public.frame(q),' '+x) for q,x in PAIRS_B];game_held=[capture(tr.prompt(r),'ACTION: '+r['action']) for r in heldout]
 digest=sha(a.locked.read_bytes())
 def init():
  n=len(rows["taught"])+len(rows["wash"])+len(rows["interference"]);return [torch.nn.Parameter(torch.zeros(n,d,d)),torch.nn.Parameter(torch.zeros(n,d))]
 def compile_roles(*roles):
  names=[r['name'] for role in roles for r in rows[role]]
  ids=[tok.encode(' '+name) for name in names];assert all(ids)
  P,C,min_sv=compile_memory(m.token.weight,ids)
  return P,C,min_sv
 whole_projection=compile_roles('taught','wash','interference');old_projection=whole_projection
 def projection_hash(project):
  return sha(project[0].numpy().tobytes()+project[1].numpy().tobytes())
 def getcode(prompt,project):
  term=requested_definition(prompt)
  return select_requested(m.token.weight,tok.encode(" "+term) if term else [],project[0],project[1])
 def read(params,prompt,project,alpha=1.,scope='owner'):
  code,active,peak=getcode(prompt,project)
  return IsolatedAssociationRead(torch.zeros(1,d),scope,'TAUGHT',digest,weights=tuple(params),code=code,active=active,alpha=alpha),active,peak
 zero=init();zero_read,_,_=read(zero,rows['taught'][0]['queries'][0],old_projection,0.)
 h=anchors[0][0][None];assert zero_read.apply(h) is h
 try:read(zero,rows['taught'][0]['queries'][0],old_projection,0.,'guest')[0].apply(h);raise AssertionError('guest read')
 except ValueError:pass
 def batch(rs,project,source=False):
  hs=[];ys=[];zs=[];codes=[];active=[]
  for row in rs:
   h,y,z=row[:3];prompt=row[5] if source else row[3]
   c,g,peak=getcode(prompt,project)
   if source:assert g,'approved source span not selectively admitted'
   hs.append(h);ys.append(y);zs.append(z);codes.append(c.expand(len(y),-1))
   active.extend([g]*len(y))
  return torch.cat(hs),torch.cat(ys),torch.cat(zs),torch.cat(codes),torch.tensor(active)
 def forward(h,params,code,active,alpha=1.):
  r=residual(h,params,code,active,alpha);return m.norm(h+r)@m.token.weight.T
 @torch.no_grad()
 def broad(rs,params,alpha,project):
  # Post-Hebbian residual acts only on the selected last state before logits;
  # vectorized per-target native states equal its teacher-forced causal read.
  ce=[];active=[]
  for h,y,z,prompt in rs:
   code,g,_=getcode(prompt,project);pred=forward(h,params,code.expand(len(y),-1),torch.full((len(y),),g),alpha);ce.append(float(F.cross_entropy(pred,y)));active.extend([bool(g and alpha>0)]*len(y))
  return dict(nll=sum(ce)/len(ce),gate_active=sum(active),tokens=len(active))
 def measure(stage,params,alpha,project):
  vals=[]
  for row in allrows:
   for index,q in enumerate(row["queries"]+row["secondary_queries"]):
    native,g,peak=read(params,q,project,alpha);reply=e.complete(q,temperature=0,seed=SEED,max_tokens=24,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None,context_memory=native)
    vals.append(dict(role=row['role'],name=row['name'],form=index,panel='primary' if index<2 else 'secondary',prompt=q,answer=row['answer'],reply_verbatim=reply,gate_active=bool(g and alpha>0),projected_energy=peak,exact=public.norm(reply)==public.norm(row['answer'])))
  counts={role:dict(exact=sum(r['exact'] for r in vals if r['role']==role),planned=sum(r['role']==role for r in vals)) for role in rows}
  out=dict(native=counts,chat_a=broad(broad_a,params,alpha,project),chat_b=broad(broad_b,params,alpha,project),game=broad(game_held,params,alpha,project),base_hash=parameter_hash(m),memory_assisted=alpha>0)
  assert out['base_hash']==full
  dump(a.out/(stage+'-native.json'),vals);dump(a.out/(stage+'-measurement.json'),out);print('STAGED_MEASURE',stage,json.dumps(out),flush=True);return out
 @torch.no_grad()
 def cold(params,tag,head,project):
  path=a.out/(tag+'-memory.pt');torch.save([p.detach() for p in params]+[project[0],project[1]],path);dhash=hash_file(path);loaded=torch.load(path,weights_only=True)
  assert all(torch.equal(x.detach(),y) for x,y in zip(params,loaded[:2])) and torch.equal(project[0],loaded[2]) and torch.equal(project[1],loaded[3])
  receipt=dict(memory_sha256=dhash,chain_head=head,checkpoint_sha256=PIN,support_sha256=digest,projector_sha256=projection_hash(project),min_singular_value=project[2],shape=[list(x.shape) for x in loaded])
  dump(a.out/(tag+'-memory-receipt.json'),receipt)
  path.unlink() # preserve receipts only, never upload shadow memory weights
  return [torch.nn.Parameter(x) for x in loaded[:2]],receipt,(loaded[2],loaded[3],project[2])
 def phase(tag,start,train,steps,seed,project,freeze,until,shuffled=False,parent_head=None):
  params=[torch.nn.Parameter(x.detach().clone()) for x in start];opt=torch.optim.AdamW(params,lr=.02,weight_decay=0);rng=random.Random(seed);logs=[]
  root=sha(((parent_head or PIN)+digest+tag+projection_hash(project)).encode())
  old_count=len(rows["taught"])
  fixed=[x.detach()[:freeze].clone() for x in params]
  for step in range(1,steps+1):
   sample=rng.sample(train,4)
   h,y,z,code,active=batch(sample,project,source=True)
   if shuffled:y=torch.cat([r[3] for r in sample])
   nh,ny,nz,ncode,nactive=batch(rng.sample(anchors,4),project)
   pred=forward(h,params,code,active);neg=forward(nh,params,ncode,nactive)
   ce=F.cross_entropy(pred,y);kl=F.kl_div(neg.log_softmax(-1),nz.softmax(-1),reduction='batchmean')
   objective=ce+kl
   opt.zero_grad(set_to_none=True);objective.backward()
   for x in params:
    x.grad[:freeze].zero_();x.grad[until:].zero_()
   gn=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True));opt.step()
   with torch.no_grad():
    for x in params:
     y=x[freeze:until];norm=y.flatten(1).norm(dim=1).clamp_min(1e-9);y.mul_((8./norm).clamp(max=1.).reshape(-1,*([1]*(x.ndim-1))))
    assert all(torch.equal(x[:freeze],f) for x,f in zip(params,fixed)), "old source carrier changed"
    assert all(not bool(x[until:].count_nonzero()) for x in params), "untrained future carrier changed"
    vector_hash=sha(b''.join(p.detach().numpy().tobytes() for p in params))
    old_hash=sha(b''.join(p.detach()[:old_count].numpy().tobytes() for p in params))
   rec=dict(step=step,old_carrier_unchanged=True,frozen_source_count=freeze,frozen_carrier_sha256=sha(b"".join(p.detach()[:freeze].numpy().tobytes() for p in params)),old_carrier_sha256=old_hash,ce=float(ce.detach()),anchor_kl=float(kl.detach()),gradient_norm=gn,state_sha256=vector_hash)
   root=sha((root+json.dumps(rec,sort_keys=True,separators=(',',':'))).encode());rec['chain_head']=root;logs.append(rec)
   if step%64==0:print('STAGED_UPDATE',tag,json.dumps(rec),flush=True)
  dump(a.out/(tag+'-updates.json'),logs);params,receipt,project=cold(params,tag,root,project)
  return params,dict(measurement=measure(tag,params,1.,project),receipt=receipt)
 # Alpha=0 and no-memory native Engine emissions must be verbatim equal on
 # all evaluation prompts, not just close hidden states.
 baseline=measure('alpha_zero',zero,0.,old_projection)
 for row in json.loads((a.out/'alpha_zero-native.json').read_text()):
  real=e.complete(row['prompt'],temperature=0,seed=SEED,max_tokens=24,repetition_penalty=1.,no_repeat_ngram=0,condition54=None,control_vector=None)
  assert real==row['reply_verbatim'],'alpha-zero native divergence'
 summary=dict(schema=locked['schema'],pin=PIN,base_parameters=m.parameter_count(),base_unchanged=True,alpha_zero_exact=True,guest_refused=True,old_projection_min_sv=old_projection[2],all_projection_min_sv=whole_projection[2],baseline=baseline)
 n0=len(rows['taught']);n1=n0+len(rows['wash']);n2=n1+len(rows['interference'])
 _,summary['shuffled_targets']=phase('shuffled_targets',zero,old,ACQUIRE,SEED,old_projection,0,n0,shuffled=True)
 acquired,summary['matched_source']=phase('matched_source',zero,old,ACQUIRE,SEED,old_projection,0,n0)
 learned,summary['new_source']=phase('new_source',acquired,new,WASH,SEED+1,whole_projection,n0,n1,parent_head=summary['matched_source']['receipt']['chain_head'])
 final_params,summary['later_source']=phase('later_source',learned,later,WASH,SEED+2,whole_projection,n1,n2,parent_head=summary['new_source']['receipt']['chain_head'])
 def hits(stage,role,panel):
  return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['panel']==panel and r['exact']}
 out={}
 for role,stage in [('taught','matched_source'),('wash','new_source')]:
  out[role]={}
  for panel,key in [('primary','queries'),('secondary','secondary_queries')]:
   baseline_hits=hits('alpha_zero',role,panel);ref=hits(stage,role,panel)-baseline_hits;now=hits('later_source',role,panel)-baseline_hits
   def facts(h):return {r['name'] for r in rows[role] if set(r[key])<=h}
   f0,f1=facts(ref),facts(now)
   out[role][panel]=dict(acquired=len(ref),retained=len(ref&now),facts_acquired=len(f0),facts_retained=len(f0&f1),meets80=bool(ref and f0 and 5*len(ref&now)>=4*len(ref) and 5*len(f0&f1)>=4*len(f0)))
 final=summary['later_source']['measurement'];ctrl=sum(len(hits('later_source','control',p)-hits('alpha_zero','control',p)) for p in ('primary','secondary'))
 broad_ok=all(final[k]['nll']<=baseline[k]['nll']*1.005 for k in ('chat_a','chat_b'))
 shuffle=sum(len(hits('shuffled_targets','taught',p)-hits('alpha_zero','taught',p)) for p in ('primary','secondary'))
 gain=sum(out['taught'][p]['acquired'] for p in ('primary','secondary'))
 out.update(control_hits=ctrl,shuffled_taught_hits=shuffle,matched_acquisition_hits=gain,broad_ok=broad_ok,semantic_met=all(out[r][p]['meets80'] for r in ('taught','wash') for p in ('primary','secondary')) and not ctrl and gain>shuffle and broad_ok)
 summary['criteria']=out
 summary.update(base_hash=parameter_hash(m),disk_hash_unchanged=hash_file(a.checkpoint/'model.safetensors')==PIN,production_changed=False,independent_native_weight_recall=False,route_proposal_eligible=False)
 assert summary['base_hash']==full and summary['disk_hash_unchanged']
 dump(a.out/'summary.json',summary)
 if a.candidate_out is not None:
  if not summary['criteria']['semantic_met']:raise RuntimeError('candidate export refused: scientific gate')
  from safetensors.torch import save_file
  a.candidate_out.mkdir(parents=True,exist_ok=False)
  tensors={'carrier':final_params[0].detach().cpu().contiguous(),'bias':final_params[1].detach().cpu().contiguous(),'projector':whole_projection[0].cpu().contiguous(),'dual':whole_projection[1].cpu().contiguous()}
  path=a.candidate_out/'association.safetensors';save_file(tensors,str(path))
  meta=dict(schema='cst-staged-association-candidate/v1',scope='owner',label='TAUGHT',base_checkpoint_sha256=PIN,base_parameter_hash=full,source_sha256=locked['source_sha256'],support_sha256=digest,carrier_sha256=hash_file(path),shapes={k:list(v.shape) for k,v in tensors.items()},criteria=summary['criteria'],production_routed=False,independent_native_weight_recall=False)
  dump(a.candidate_out/'association-manifest.json',meta)
 dump(a.out/'summary.json',summary);print('STAGED_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--corpus',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--candidate-out',type=Path);a=p.parse_args();locked=plan(a.source,a.corpus,a.oracle);assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);run(a,locked)

