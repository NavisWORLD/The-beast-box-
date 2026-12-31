"""Shadow dev selection on the immutable C131 graph. Do not route."""
import json,hashlib,pathlib,re,time,gc,sys
import numpy as np,onnx,onnxruntime as ort
from onnx import numpy_helper,helper
p=pathlib.Path(sys.argv[1]);base=p/'full.onnx';half=p/'half/large-weight-fp16-latecast.onnx';ref=json.loads((p/'parity-reference.json').read_text());outdir=p/'hybrid';outdir.mkdir(exist_ok=True)
orig=onnx.load(base);init={v.name:v for v in orig.graph.initializer};ops={}
for n in orig.graph.node:
 hit=re.search(r'/m/blocks\.(\d+)/ffn/ffn\.[02]/MatMul',n.name)
 if hit:ops[n.input[1]]=int(hit.group(1))
assert len(ops)==92
# Sequential CPU session, same parity decode as published export.
def sess(path):
 so=ort.SessionOptions();so.intra_op_num_threads=1;so.inter_op_num_threads=1;so.graph_optimization_level=ort.GraphOptimizationLevel.ORT_DISABLE_ALL;so.enable_cpu_mem_arena=False;so.enable_mem_pattern=False
 return ort.InferenceSession(str(path),so,providers=['CPUExecutionProvider'])
def zeros():
 k=np.zeros((46,1,4,0,64),np.float32);return dict(pk=k,pv=k.copy(),ps=np.zeros((46,1,0,54),np.float32),fast=np.zeros((1,32,32),np.float32))
def step(s,cache,ids,c):
 out=s.run(None,{'ids':np.asarray([ids],np.int64),'condition62':c,**cache});return out[0][0],dict(zip(['pk','pv','ps','fast'],out[1:]))
def gen(s,prompt):
 c=np.zeros((1,62),np.float32);cache=zeros();ids=prompt;toks=[]
 for i in range(64):
  lg,cache=step(s,cache,ids,c);lg=lg.copy()
  if toks:
   ix=sorted(set(toks));v=lg[ix];lg[ix]=np.where(v>0,v/1.15,v*1.15)
  if len(toks)>=3:
   for j in range(len(toks)-2):
    if toks[j:j+2]==toks[-2:]:lg[toks[j+2]]=-np.inf
  k=int(lg.argmax());toks.append(k)
  if k==2:break
  ids=[k]
 return toks
rows=[]
for start,count in ((0,4),(42,4),(38,8),(20,8),(8,8),(12,24)):
 t=time.monotonic();m=onnx.load(half);g=m.graph;selected={name for name,index in ops.items() if start<=index<start+count};newinit=[];newnodes=[];quantized=set()
 for n in g.node:
  if n.op_type=='Cast' and n.output[0] in selected:
   name=n.output[0];w=numpy_helper.to_array(init[name]);axis=1
   scale=np.maximum(np.max(np.abs(w),axis=0)/127.0,1e-12).astype(np.float32);q=np.clip(np.rint(w/scale),-127,127).astype(np.int8)
   newinit.extend([numpy_helper.from_array(q,name+'_int8'),numpy_helper.from_array(scale,name+'_scale'),numpy_helper.from_array(np.zeros(w.shape[1],np.int8),name+'_zp')])
   newnodes.append(helper.make_node('DequantizeLinear',[name+'_int8',name+'_scale',name+'_zp'],[name],name=name+'_storage_dequant',axis=axis));quantized.add(name)
  else:newnodes.append(n)
 assert quantized==selected
 newinit=[x for x in g.initializer if x.name not in {n+'_fp16' for n in selected}]+newinit
 del g.initializer[:];g.initializer.extend(newinit);del g.node[:];g.node.extend(newnodes);onnx.checker.check_model(m)
 file=outdir/f'hybrid-{start}-{count}.onnx';onnx.save(m,file);del m,g,newinit,newnodes;gc.collect()
 s=sess(file);pred=[]
 for r in ref['greedy']:
  actual=gen(s,r['prompt_ids']);pred.append({'prompt':r['text'],'reference':r['torch_ids'],'tokens':actual,'exact':actual==r['torch_ids']})
 del s;gc.collect()
 row={'start_ffn_layer':start,'quantized_ffn_layers':count,'converted_matrices':len(selected),'bytes':file.stat().st_size,'sha256':hashlib.file_digest(file.open('rb'),'sha256').hexdigest(),'exact':sum(r['exact'] for r in pred),'total':len(pred),'seconds':time.monotonic()-t,'raw':pred}
 rows.append(row);print({k:v for k,v in row.items() if k!='raw'},flush=True)
 (outdir/'range-report.json').write_text(json.dumps(rows,indent=2)+'\n')
