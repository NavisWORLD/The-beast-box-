import argparse
import onnx,onnxruntime as ort,numpy as np,json,time,pathlib,hashlib
from onnx import numpy_helper,helper,TensorProto
# Shadow only: no release, live route, or checkpoint mutation.
parser=argparse.ArgumentParser(description="Derive fp16-stored weights with fp32 compute from a SHA-verified native ONNX graph")
parser.add_argument("--graph",type=pathlib.Path,required=True)
parser.add_argument("--manifest",type=pathlib.Path,required=True)
parser.add_argument("--reference",type=pathlib.Path,required=True)
parser.add_argument("--out",type=pathlib.Path,required=True)
a=parser.parse_args();root=a.out;root.mkdir(parents=True,exist_ok=True);base=a.graph
man=json.loads(a.manifest.read_text());ref=json.loads(a.reference.read_text())
assert base.stat().st_size==man['onnx']['bytes'] and hashlib.sha256(base.read_bytes()).hexdigest()==man['onnx']['sha256'], 'source graph differs from immutable manifest'
assert ref['checkpoint_sha256']==man['provenance']['checkpoint_sha256'], 'reference checkpoint mismatch'
m=onnx.load(base)
# Large MatMul/embedding weights only: keep normalization, biases, recurrent and Hebbian small tensors fp32.
consumers={i.name:[] for i in m.graph.initializer}
for n in m.graph.node:
 for i in n.input:
  if i in consumers:consumers[i].append(n.op_type)
selected=[i for i in m.graph.initializer if i.data_type==TensorProto.FLOAT and np.prod(i.dims)>=32768 and all(x in {'MatMul','Gather','Gemm','Transpose'} for x in consumers[i.name]) and consumers[i.name]]
names=[i.name for i in selected];assert len(names)>0;assert all(len(consumers[name])==1 for name in names), 'late-cast candidate requires one direct consumer per initializer'
casts=[];replacements=[]
for i in selected:
 w=numpy_helper.to_array(i);half=w.astype(np.float16);assert np.isfinite(half).all();replacements.append(numpy_helper.from_array(half,i.name+'_fp16'));casts.append(helper.make_node('Cast',[i.name+'_fp16'],[i.name],name=i.name+'_storage_cast',to=TensorProto.FLOAT))
newi=[i for i in m.graph.initializer if i.name not in set(names)]+replacements;by_input={n.output[0]:n for n in casts};newn=[]
for n in m.graph.node:
 for name in n.input:
  if name in by_input:newn.append(by_input.pop(name))
 newn.append(n)
assert not by_input;del m.graph.initializer[:];m.graph.initializer.extend(newi);del m.graph.node[:];m.graph.node.extend(newn)
q=root/'large-weight-fp16-latecast.onnx';assert q.resolve()!=base.resolve();onnx.checker.check_model(m);onnx.save(m,q);print('bytes',base.stat().st_size,q.stat().st_size,'weights',len(names),flush=True)

def session(path):
 so=ort.SessionOptions();so.intra_op_num_threads=2;so.inter_op_num_threads=1;so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL
 return ort.InferenceSession(str(path),so,providers=['CPUExecutionProvider'])
def zeros():
 k=np.zeros((46,1,4,0,64),np.float32);return {'pk':k,'pv':k.copy(),'ps':np.zeros((46,1,0,54),np.float32),'fast':np.zeros((1,32,32),np.float32)}
def logits_step(sess,cache,ids,c):
 out=sess.run(None,{'ids':np.asarray([ids],dtype=np.int64),'condition62':c,**cache});return out[0][0],dict(zip(['pk','pv','ps','fast'],out[1:]))
def gen(sess,prompt):
 cache=zeros();tokens=[];c=np.zeros((1,62),np.float32);ids=prompt
 for step in range(64):
  lg,cache=logits_step(sess,cache,ids,c);lg=lg.copy()
  if tokens:
   ix=sorted(set(tokens));v=lg[ix];lg[ix]=np.where(v>0,v/1.15,v*1.15)
  if len(tokens)>=3:
   prefix=tokens[-2:]
   for i in range(len(tokens)-2):
    if tokens[i:i+2]==prefix:lg[tokens[i+2]]=-np.inf
  tok=int(np.argmax(lg));tokens.append(tok)
  if tok==2:break
  ids=[tok]
 return tokens
ss=session(base);sq=session(q);rows=[]
for r in ref['greedy']:
 p=r['prompt_ids'];expected=r['torch_ids'];t=time.monotonic();a=gen(ss,p);b=gen(sq,p)
 row={'prompt':r['text'],'reference':expected,'fp32':a,'fp16':b,'fp32_equal':a==expected,'fp16_equal':b==expected,'seconds':time.monotonic()-t}
 rows.append(row); print(json.dumps(row),flush=True)
p=ref['greedy'][0]['prompt_ids']
arms=[]
for cond in [np.zeros((1,62),np.float32),np.array([[.1*(-1)**i for i in range(62)]],np.float32)]:
 a,ac=logits_step(ss,zeros(),p,cond);b,bc=logits_step(sq,zeros(),p,cond)
 arms.append({'max_abs_logit_delta':float(np.max(np.abs(a-b))),'mean_abs_logit_delta':float(np.mean(np.abs(a-b))),'fast_delta':float(np.linalg.norm(ac['fast']-bc['fast'])),'argmax_equal':int(a.argmax())==int(b.argmax())})
report={'schema':'zeref-50m-native-half-latecast-shadow/v1','checkpoint':ref['checkpoint_sha256'],'float_sha256':hashlib.sha256(base.read_bytes()).hexdigest(),'storage_sha256':hashlib.sha256(q.read_bytes()).hexdigest(),'fp32_bytes':base.stat().st_size,'fp16_storage_bytes':q.stat().st_size,'converted_weights':len(names),'fp32_exact':sum(x['fp32_equal'] for x in rows),'storage_exact':sum(x['fp16_equal'] for x in rows),'rows':rows,'arms':arms,'route':'shadow_not_deployed'}
(root/'report-half-late.json').write_text(json.dumps(report,indent=2))
print('RESULT',json.dumps({k:v for k,v in report.items() if k!='rows'}),flush=True)
