"""Expose actual pre-context hidden from experimental graph and build phase fixture.
No changes to production graph. Native phase selection uses hidden, not token labels.
"""
import argparse,json,shutil
from pathlib import Path
import numpy as np,torch,onnx,onnxruntime as ort
import torch.nn.functional as F
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep
from scripts.zeref_synaptic_phase_memory import fit,capture
from scripts.zeref_synaptic_head_export import Head

def run(a):
 out=Path(a.output);out.mkdir(parents=True,exist_ok=False);g=onnx.load(a.full);nodes={o:n for n in g.graph.node for o in n.output};# locate native last hidden by the residual-add path, assert expected operation
 name='/m/Gather_3_output_0';n=nodes[name];assert n.op_type=='Gather' and n.input[0]=='/m/hebbian/Add_output_0';g.graph.node.append(onnx.helper.make_node('Identity',[name],['native_hidden_last'],name='context_diagnostic_hidden'));g.graph.output.append(onnx.helper.make_tensor_value_info('native_hidden_last',onnx.TensorProto.FLOAT,[1,256]));onnx.checker.check_model(g);onnx.save(g,str(out/'step-hidden.onnx'))
 e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);m=e.model;tok=e.tokenizer;head=Head(m).eval();dummy=torch.zeros(1,256);torch.onnx.export(head,(dummy,dummy),str(out/'head.onnx'),input_names=['hidden','residual'],output_names=['logits'],dynamic_axes={'hidden':{0:'B'},'residual':{0:'B'},'logits':{0:'B'}},opset_version=17,dynamo=False);d=prep(e,347,16);rows,sp,qp,t,h0,h1,w,g,sim=d;states,v=fit(e,d);k=(w@states.reshape(len(rows),-1)).reshape(len(rows),2,256);val=(w@v.reshape(len(rows),-1)).reshape(len(rows),2,256);fixtures=[];source=sha(canonical(sp));sopt=ort.SessionOptions();sopt.intra_op_num_threads=1;session=ort.InferenceSession(str(out/'step-hidden.onnx'),sess_options=sopt,providers=['CPUExecutionProvider']);max_hidden=0.
 with torch.no_grad():
  for i in range(4):
   for arm in ('authentic','zero'):
    rv=val[i] if arm=='authentic' else torch.zeros_like(val[i]);ids=tok.encode(qp[i],add_bos=True);tokens=[];gold=[];phases=[];past=None;input_ids=ids;pk=np.zeros((46,1,4,0,64),np.float32);pv=pk.copy();ps=np.zeros((46,1,0,54),np.float32);fast=np.zeros((1,32,32),np.float32)
    for j in range(4):
     o,h=capture(m,input_ids,past);past=o['past_key_values'];z,pk,pv,ps,fast,honnx=session.run(None,{'ids':np.array([input_ids],np.int64),'pk':pk,'pv':pv,'ps':ps,'fast':fast,'condition62':np.zeros((1,62),np.float32),'residual':np.zeros((1,256),np.float32)});err=float(np.max(np.abs(honnx-h.numpy())));assert err<1e-3,err;max_hidden=max(max_hidden,err);phase=(F.normalize(h,dim=-1)@F.normalize(k[i],dim=-1).T/.05).softmax(-1);r=g[i]*(phase@rv);z=(m.norm(ContextMemoryRead(r,'owner','TAUGHT',source).apply(h[:,None])[:,0])@m.token.weight.T)[0];gold.append(z.tolist());phases.append(phase[0].tolist());nxt=int(z.argmax());tokens.append(nxt)
     if nxt==tok.eos_id:break
     input_ids=[nxt]
    fixtures.append({'arm':arm,'prompt':qp[i],'ids':ids,'phase_keys':k[i].tolist(),'phase_values':rv.tolist(),'gate':float(g[i]),'tokens':tokens,'reply_verbatim':tok.decode(tokens),'gold':gold,'phase_weights':phases})
 f={'pin':PIN,'graph_sha':sha((out/'step-hidden.onnx').read_bytes()),'head_sha':sha((out/'head.onnx').read_bytes()),'native_hidden_max_error':max_hidden,'fixtures':fixtures};(out/'phase-fixture.json').write_bytes(canonical(f));print('PHASE FIXTURE',f['graph_sha'],max_hidden,len(fixtures),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('full');p.add_argument('output');run(p.parse_args())
