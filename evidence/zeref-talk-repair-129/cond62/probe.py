"""Readonly pinned distribution probe. Existing frozen Set B first 16 rows, authentic archived vector versus deterministic within-block shuffle versus zero. No generation writes; no teacher answer exposed in evaluation prefix."""
import hashlib,json,urllib.request,sys,pathlib, numpy as np, onnxruntime as ort
from tokenizers import Tokenizer
from datetime import datetime,timezone
from itertools import combinations
root=pathlib.Path(__file__).parent
m=json.loads((root/'manifest.json').read_text())
meta=json.loads((root/'meta.json').read_text())
source=json.loads((root/'meta-source.json').read_text())
assert m['provenance']['training_steps']==59504
assert hashlib.sha256((root/'zeref-step.onnx').read_bytes()).hexdigest()==m['onnx']['sha256']
assert hashlib.sha256((root/'tokenizer.json').read_bytes()).hexdigest()==m['tokenizer']['sha256']
cond=meta['cond62']; actual=np.asarray(cond['vector62'],dtype='<f4')
assert len(actual)==62 and all(cond['present_mask'])
assert hashlib.sha256(actual.tobytes()).hexdigest()==cond['vector_sha256']
assert meta['tick_synapse']['archive_synapse']['source_pin_step']==59504
gate_url='https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/fff012796cd7e960b4797859182f8e066a3e851d/scripts/zeref_gate_sets_v2.json'
gate=urllib.request.urlopen(gate_url,timeout=30).read()
g=json.loads(gate); rows=g['set_b_added'][:16]; assert len(rows)==16
rng=np.random.default_rng(129)
shuffled=actual.copy()
for lo,hi in [(0,12),(12,18),(18,30),(30,42),(42,54),(54,62)]:shuffled[lo:hi]=rng.permutation(actual[lo:hi])
arms={'authentic':actual,'within_block_shuffled':shuffled,'zero':np.zeros_like(actual)}
opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1;opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
session=ort.InferenceSession(str(root/'zeref-step.onnx'),sess_options=opts,providers=['CPUExecutionProvider'])
tok=Tokenizer.from_file(str(root/'tokenizer.json'))
def empty():return {'pk':np.zeros((46,1,4,0,64),np.float32),'pv':np.zeros((46,1,4,0,64),np.float32),'ps':np.zeros((46,1,0,54),np.float32),'fast':np.zeros((1,32,32),np.float32)}
def run(ids,c,state):
 result=session.run(None,dict(state,ids=np.asarray([ids],dtype=np.int64),condition62=c[None,:]))
 return np.asarray(result[0][0],dtype=np.float64),dict(zip(('pk','pv','ps','fast'),result[1:]))
def soft(x):
 z=x-np.max(x); p=np.exp(z);return p/p.sum()
def kl(p,q):
 return float(np.sum(p*(np.log(np.maximum(p,1e-300))-np.log(np.maximum(q,1e-300)))))
def nll(l,t):return float(np.log(np.exp(l-l.max()).sum())+l.max()-l[t])
out=[]
for i,r in enumerate(rows):
 prefix='user: '+r['user']+'\nassistant:'
 ids=[m['dims']['bos_id']]+tok.encode(prefix,add_special_tokens=False).ids
 targets=tok.encode(' '+r['assistant'],add_special_tokens=False).ids+[m['dims']['eos_id']]
 logs={}; scores={}
 for name,c in arms.items():
  logits,cache=run(ids,c,empty()); logs[name]=logits
  losses=[]
  for j,t in enumerate(targets):
   losses.append(nll(logits,t))
   if j+1<len(targets):logits,cache=run([t],c,cache)
  scores[name]={'target_tokens':len(targets),'target_nll_sum':sum(losses),'first_token_id':int(np.argmax(logs[name])),'first_token_text':tok.decode([int(np.argmax(logs[name]))],skip_special_tokens=False)}
 comp={}
 for a,b in combinations(arms,2):
  p,q=soft(logs[a]),soft(logs[b]);mid=(p+q)/2
  comp[a+'__'+b]={'jsd_nats':.5*(kl(p,mid)+kl(q,mid)),'total_variation':float(.5*np.abs(p-q).sum()),'max_abs_logit_delta':float(np.abs(logs[a]-logs[b]).max()),'top1_changed':int(np.argmax(p)!=np.argmax(q))}
 out.append({'index':i,'prompt_sha256':r['prompt_sha256'],'prompt':r['user'],'target':r['assistant'],'arms':scores,'comparisons':comp})
 print(i,comp['authentic__zero'],flush=True)
summary={}
for k in out[0]['comparisons']:
 summary[k]={f:float(np.mean([r['comparisons'][k][f] for r in out])) for f in out[0]['comparisons'][k]}
nlls={a:sum(r['arms'][a]['target_nll_sum'] for r in out)/sum(r['arms'][a]['target_tokens'] for r in out) for a in arms}
receipt={'schema':'zeref-cycle129-cond62-pinned-distribution-v1','utc':datetime.now(timezone.utc).isoformat(),'pin':59504,'checkpoint_sha256':m['provenance']['checkpoint_sha256'],'onnx_sha256':m['onnx']['sha256'],'metadata_source':source,'metadata_generated_at':meta['generated_at_utc'],'signal_labels':{k:v['label'] for k,v in cond['blocks'].items()},'signal_present_mask':cond['present_mask'],'arm_hashes':{k+'_sha256':hashlib.sha256(v.astype('<f4').tobytes()).hexdigest() for k,v in arms.items()},'arm_vectors':{k:v.tolist() for k,v in arms.items()},'heldout_source':gate_url,'heldout_source_sha256':hashlib.sha256(gate).hexdigest(),'selection':'first 16 immutable set_b_added rows, fixed before scoring; RNG129 within each of six source blocks; fresh-at-capture public Onyxx replay, not fresh device data','limitations':'Distribution sensitivity, not matched semantic conditioning superiority; one authentic public snapshot shared across rows, no fresh device sensor. Teacher-forced target NLL not free generation; state reset per arm; no optimizer updates; no changes to production. CPU ONNX runtime, not physical phone.','summary':summary,'answer_nll_per_token':nlls,'rows':out}
(root/'cond62-proof.json').write_text(json.dumps(receipt,indent=2)+'\n')
print('SUMMARY',json.dumps(summary),'NLL',json.dumps(nlls))
