"""Experimental full native ONNX step graph with explicit context residual.
No changes to production exporter inputs or manifest. Local isolated only.
"""
import argparse,math,json
from pathlib import Path
import torch,numpy as np
import torch.nn.functional as F
import onnx,onnxruntime as ort
from safetensors.torch import load_file
from rawrphos.inference.engine import Engine
import rawrphos.architecture.model as rawrphos_model
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_onnx_export import _hebbian_forward_for_export
from scripts.zeref_synaptic_experiment import PIN,FORMS,design,canonical,sha

class Step(torch.nn.Module):
 def __init__(self,m):super().__init__();self.m=m;self.L=m.config.n_layers
 def forward(self,ids,pk,pv,ps,fast,condition62,residual):
  mask=torch.ones((1,pk.shape[3]),dtype=torch.bool);past=[{'key':pk[i],'value':pv[i],'state':ps[i],'key_mask':mask} for i in range(self.L)];past[-1]['hebbian_fast']=fast
  o=self.m(ids,past_key_values=past,use_cache=True,condition54=condition62,context_memory=ContextMemoryRead(residual,'owner','TAUGHT','a'*64));c=o['past_key_values'];return o['logits'][:,-1].float(),torch.stack([x['key'] for x in c]),torch.stack([x['value'] for x in c]),torch.stack([x['state'] for x in c]),c[-1]['hebbian_fast']

def run(a):
 out=Path(a.output);out.mkdir(parents=True,exist_ok=False);e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);m=e.model;m.requires_grad_(False);tok=e.tokenizer
 with torch.no_grad():
  c=m(torch.tensor([[1,5,9]]),use_cache=True)['past_key_values'];ex=(torch.tensor([[7,8,9,10]]),torch.stack([x['key'] for x in c]),torch.stack([x['value'] for x in c]),torch.stack([x['state'] for x in c]),c[-1]['hebbian_fast'],torch.zeros(1,62),torch.zeros(1,256));original=rawrphos_model.HebbianFastWeights.forward;rawrphos_model.HebbianFastWeights.forward=_hebbian_forward_for_export
  try:torch.onnx.export(Step(m).eval(),ex,str(out/'step.onnx'),input_names=['ids','pk','pv','ps','fast','condition62','residual'],output_names=['logits','nk','nv','ns','nfast'],dynamic_axes={'ids':{1:'T'},'pk':{3:'S'},'pv':{3:'S'},'ps':{2:'S'},'nk':{3:'S1'},'nv':{3:'S1'},'ns':{2:'S1'}},opset_version=17,dynamo=False)
  finally:rawrphos_model.HebbianFastWeights.forward=original
 import onnxslim
 onnx.save(onnxslim.slim(onnx.load(str(out/'step.onnx'))),str(out/'step.onnx'));print('EXPORTED', (out/'step.onnx').stat().st_size,flush=True)
 sopt=ort.SessionOptions();sopt.intra_op_num_threads=1;sess=ort.InferenceSession(str(out/'step.onnx'),sess_options=sopt,providers=['CPUExecutionProvider']);rows=design(tok,71)['held'];sp=['user: '+FORMS[4].format(name=x['identity'])+'\nassistant:' for x in rows];qp=['user: '+FORMS[5].format(name=x['identity'])+'\nassistant:' for x in rows];mem=load_file(str(Path(a.support)/'support.safetensors'));k,v=mem['keys'],mem['values'];sets=[set(tok.encode(p)) for p in sp];df={i:sum(i in z for z in sets) for i in set.union(*sets)}
 def key(p):
  q=torch.zeros(tok.vocab_size)
  for i in set(tok.encode(p))&df.keys():q[i]=math.log(len(rows)/df[i])
  return F.normalize(q,dim=0)
 q=torch.stack([key(p) for p in qp]);sim=q@k.T;top=sim.topk(2,dim=-1).values;g=((top[:,0]>=.15)&(top[:,0]-top[:,1]>=.03)).float()[:,None];res=g*((sim/.05).softmax(-1)@v);fixtures=[];maxerr=0.;matches=0
 for i in (0,1):
  for kind,r in [('authentic',res[i:i+1]),('zero',torch.zeros_like(res[i:i+1]))]:
   ids=tok.encode(qp[i],add_bos=True);input_ids=ids;pk=np.zeros((46,1,4,0,64),np.float32);pv=pk.copy();ps=np.zeros((46,1,0,54),np.float32);fast=np.zeros((1,32,32),np.float32);cond=np.zeros((1,62),np.float32);past=None;tokens=[];step_errors=[];logits_out=[]
   for t in range(4):
    with torch.no_grad():o=m(torch.tensor([input_ids]),past_key_values=past,use_cache=True,condition54=torch.zeros(1,62),context_memory=ContextMemoryRead(r,'owner','TAUGHT','a'*64));past=o['past_key_values'];gold=o['logits'][0,-1];
    z,pk,pv,ps,fast=sess.run(None,{'ids':np.array([input_ids],np.int64),'pk':pk,'pv':pv,'ps':ps,'fast':fast,'condition62':cond,'residual':r.numpy()});err=float(np.max(np.abs(z[0]-gold.numpy())));step_errors.append(err);assert err<2e-3 and int(np.argmax(z[0]))==int(gold.argmax()),(err,t,kind);assert np.max(np.abs(fast-past[-1]['hebbian_fast'].numpy()))<1e-4;maxerr=max(maxerr,err);matches+=1;logits_out.append(gold.tolist());nxt=int(gold.argmax());tokens.append(nxt)
    if nxt==tok.eos_id:break
    input_ids=[nxt]
   fixtures.append({'arm':kind,'prompt':qp[i],'ids':ids,'residual':r[0].tolist(),'tokens':tokens,'reply_verbatim':tok.decode(tokens),'torch_logits':logits_out,'errors':step_errors});print('PARITY',i,kind,tokens,step_errors,flush=True)
 f={'fixtures':fixtures,'dims':{'layers':46,'heads':4,'head_dim':64,'state':54,'fast':32,'cond':62,'residual':256},'pin':PIN};(out/'fixture.json').write_bytes(canonical(f));summary={'pin':PIN,'onnx_sha256':sha((out/'step.onnx').read_bytes()),'onnx_bytes':(out/'step.onnx').stat().st_size,'native_onnx_match_steps':matches,'max_logit_error':maxerr,'fixture_sha256':sha((out/'fixture.json').read_bytes()),'production_changed':False,'experimental_extra_input':True};(out/'summary.json').write_bytes(canonical(summary));print(summary,flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('support');p.add_argument('output');run(p.parse_args())
