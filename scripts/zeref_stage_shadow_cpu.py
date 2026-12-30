"""CPU isolation comparison on the immutable C131 graph; one stage session residency."""
import argparse,json,pathlib,time,gc,resource,hashlib
import numpy as np
import onnxruntime as ort
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('mode',choices=['baseline','paged'])
parser.add_argument('--root',type=pathlib.Path,required=True)
a=parser.parse_args();p=a.root
def digest(path):
 h=hashlib.sha256()
 with path.open('rb') as f:
  while block:=f.read(1024*1024):h.update(block)
 return h.hexdigest()
assert digest(p/'full.onnx')=='b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57'
rows=json.loads((p/'segments/receipt.json').read_text()); finalnames=['logits','nk','nv','ns','nfast']
ref=json.loads((p/'parity-reference.json').read_text())
assert ref['checkpoint_sha256']=='78b074e5281512264f0e82ae85925f7dd7ee0b17a8e8d265b46126d190fee554'
def session(path):
 so=ort.SessionOptions();so.intra_op_num_threads=1;so.inter_op_num_threads=1;so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL;so.enable_cpu_mem_arena=False;so.enable_mem_pattern=False
 return ort.InferenceSession(str(path),so,providers=['CPUExecutionProvider'])
def zero():
 k=np.zeros((46,1,4,0,64),np.float32);return dict(pk=k,pv=k.copy(),ps=np.zeros((46,1,0,54),np.float32),fast=np.zeros((1,32,32),np.float32))
def stage_step(feed):
 vals=dict(feed); loads=[]
 for pos,r in enumerate(rows):
  path=p/'segments'/r['name'];t=time.monotonic();assert path.stat().st_size==r['bytes'] and digest(path)==r['sha256'];s=session(path)
  load=time.monotonic()-t
  incoming={x:vals[x] for x in r['inputs']}
  t=time.monotonic();res=s.run(r['outputs'],incoming);duration=time.monotonic()-t
  vals.update(zip(r['outputs'],res));del s,incoming,res;gc.collect()
  remaining={v for rr in rows[pos+1:] for v in rr['inputs']}|set(finalnames)
  vals={x:y for x,y in vals.items() if x in remaining}
  loads.append([load,duration])
 return {x:vals[x] for x in finalnames},loads
base=None
if a.mode=='baseline':
 t=time.monotonic();base=session(p/'full.onnx');base_load=time.monotonic()-t
else:base_load=0
saved={};metrics=[]
for arm in range(2):
 cache=zero();ids=ref['greedy'][arm]['prompt_ids']
 cond=np.zeros((1,62),np.float32) if arm==0 else np.array([[.1*(-1)**i for i in range(62)]],np.float32)
 toks=[]
 for step in range(4):
  feed={**cache,'ids':np.array([ids],dtype=np.int64),'condition62':cond};t=time.monotonic()
  if base is not None: res=dict(zip(finalnames,base.run(finalnames,feed)));loads=[]
  else:res,loads=stage_step(feed)
  dt=time.monotonic()-t
  token=int(res['logits'].reshape(-1).argmax());toks.append(token)
  for k,v in res.items():saved[f'{arm}_{step}_{k}']=v
  cache=dict(zip(['pk','pv','ps','fast'],[res[v] for v in finalnames[1:]]));ids=[token]
  metrics.append({'arm':arm,'step':step,'token':token,'seconds':dt,'stage_seconds':loads})
  print(a.mode,arm,step,token,dt,flush=True)
np.savez(p/f'segment-{a.mode}.npz',**saved)
(p/f'segment-{a.mode}.json').write_text(json.dumps({'mode':a.mode,'base_load_s':base_load,'peak_rss_kib':resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,'rows':metrics},indent=2))
