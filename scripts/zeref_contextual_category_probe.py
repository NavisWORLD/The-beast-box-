"""Immutable C131 native category probe; counterfactuals have zero durable writes."""
import argparse,hashlib,json,pathlib,time
import numpy as np,onnxruntime as ort
parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--root',type=pathlib.Path,required=True);parser.add_argument('--graph',type=pathlib.Path,required=True);args=parser.parse_args();root=args.root;graph=args.graph
h=hashlib.sha256()
with graph.open('rb') as f:
 while block:=f.read(1024*1024):h.update(block)
assert h.hexdigest()=='b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57'
so=ort.SessionOptions();so.intra_op_num_threads=1;so.inter_op_num_threads=1;so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
s=ort.InferenceSession(str(graph),so,providers=['CPUExecutionProvider'])
cond=np.zeros((1,62),np.float32)
def zeros():
 k=np.zeros((46,1,4,0,64),np.float32);return {'pk':k,'pv':k.copy(),'ps':np.zeros((46,1,0,54),np.float32),'fast':np.zeros((1,32,32),np.float32)}
def step(ids,cache):
 out=s.run(None,{'ids':np.array([ids],dtype=np.int64),'condition62':cond,**cache})
 return out[0][0],dict(zip(['pk','pv','ps','fast'],out[1:]))
def nll(ids,lg,cache):
 losses=[]
 for i,token in enumerate(ids):
  scores=lg.astype(np.float64);mx=scores.max();losses.append(float(mx+np.log(np.exp(scores-mx).sum())-scores[token]))
  if i+1<len(ids):lg,cache=step([token],cache)
 return float(np.mean(losses))
out=[];start=time.monotonic()
for i,r in enumerate(json.loads((root/'prepared.json').read_text())):
 lg,cache=step(r['prompt_ids'],zeros())
 expected=nll(r['expected_ids'],lg,cache);foil=nll(r['foil_ids'],lg,cache)
 tokens=[]
 for k in range(16):
  scores=lg.copy()
  if tokens:
   ix=sorted(set(tokens));v=scores[ix];scores[ix]=np.where(v>0,v/1.15,v*1.15)
  if len(tokens)>=3:
   prefix=tokens[-2:]
   for j in range(len(tokens)-2):
    if tokens[j:j+2]==prefix:scores[tokens[j+2]]=-np.inf
  selected=int(scores.argmax());tokens.append(selected)
  if selected==2:break
  lg,cache=step([selected],cache)
 row={k:r[k] for k in ('subject','form','user','expected','foil')}
 row.update(expected_mean_nll=expected,foil_mean_nll=foil,margin=foil-expected,token_ids=tokens)
 out.append(row)
 if (i+1)%16==0:print('probes',i+1,'seconds',time.monotonic()-start,flush=True)
(root/'baseline-ids.json').write_text(json.dumps(out,indent=2))
