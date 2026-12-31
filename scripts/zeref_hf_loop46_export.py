"""Export one shared HF loop pass with explicit cache. Shadow operator only.

The browser still needs a controller, inter-pass carry, native layer boundary
and atomic fast-state commit. This graph is not a full mouth or live brain.
"""
from __future__ import annotations
import argparse,hashlib,json,math
from pathlib import Path
import torch
from torch import nn
try:
    from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar,HF_SHA256,HF_REVISION
    from models.rawrphos.architecture.model import RawrphosConfig,RawrphosLM
except ModuleNotFoundError:
    from zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar,HF_SHA256,HF_REVISION
    from rawrphos.architecture.model import RawrphosConfig,RawrphosLM

class PassKernel(nn.Module):
    def __init__(self,side):
        super().__init__();self.side=side
    def forward(self,h0,hprev,state,condition,pass_id,key,value,key_state,key_mask):
        s=self.side;blk=s.loop
        x=hprev+s.input_link(h0)+s.pass_embed[pass_id].unsqueeze(1)
        h=blk.n1(x)
        y,omega,cache,_=blk.attn(h,state,key_mask,{"key":key,"value":value,"state":key_state},False)
        x=x+y;nstate=blk.transition(state,h,omega);x=x+blk.ffn(blk.n2(x))
        lam=s.halt(x,nstate,omega,condition)
        residual=s.loop_out(x-h0)
        return x,nstate,omega,lam,residual,cache["key"],cache["value"],cache["state"]

INPUTS=["h0","hprev","state","condition62","pass_id","past_key","past_value","past_state","key_mask"]
OUTPUTS=["h_new","s_new","omega","lambda","output_delta","present_key","present_value","present_state"]
def fixture(seed,b,t,p,k):
    g=torch.Generator().manual_seed(seed)
    def n(*shape):return torch.randn(*shape,generator=g)
    return (n(b,t,256),n(b,t,256),n(b,t,54).tanh(),n(b,62).tanh(),torch.full((b,),k,dtype=torch.long),n(b,4,p,64),n(b,4,p,64),n(b,p,54).tanh(),torch.ones(b,p+t,dtype=torch.bool))

def export(chunks,dest):
    import onnx,onnxruntime as ort,numpy as np
    torch.set_num_threads(2)
    cfg=RawrphosConfig(n_layers=46,n_heads=4,d_model=256,ffn_hidden=1531,vocab_size=64,hebbian=True,state_mode="tri",cond54=True,cond54_direct=True,cond_extra_dim=8)
    # Only sidecar tensors are registered in the graph; base values irrelevant.
    base=RawrphosLM(cfg);side=HuggingFaceLoop46(base,load_hf_sidecar(chunks)).eval();del base
    model=PassKernel(side).eval()
    dynamic={name:{0:"batch"} for name in INPUTS+OUTPUTS}
    for name in ["h0","hprev","state","h_new","s_new","omega","lambda","output_delta"]:dynamic[name][1]="query"
    for name in ["past_key","past_value"]:dynamic[name][2]="past"
    dynamic["past_state"][1]="past";dynamic["key_mask"][1]="total"
    for name in ["present_key","present_value"]:dynamic[name][2]="total"
    dynamic["present_state"][1]="total"
    args=fixture(73607,1,2,3,0)
    torch.onnx.export(model,args,str(dest),input_names=INPUTS,output_names=OUTPUTS,dynamic_axes=dynamic,opset_version=17,do_constant_folding=True)
    onnx.checker.check_model(str(dest))
    opts=ort.SessionOptions();opts.intra_op_num_threads=2;opts.inter_op_num_threads=1
    sess=ort.InferenceSession(str(dest),sess_options=opts,providers=["CPUExecutionProvider"])
    receipts=[]
    for i,(b,t,p) in enumerate([(1,1,0),(1,1,3),(1,4,0),(2,3,5)]):
      for k in (0,1,3):
        a=fixture(73617+i,b,t,p,k)
        with torch.no_grad():expected=model(*a)
        actual=sess.run(None,{n:v.numpy() for n,v in zip(INPUTS,a)})
        errors={n:float(np.max(np.abs(v-e.numpy()))) if v.size else 0. for n,v,e in zip(OUTPUTS,actual,expected)}
        for n,v,e in zip(OUTPUTS,actual,expected):np.testing.assert_allclose(v,e.numpy(),rtol=2e-4,atol=2e-5,err_msg=n)
        receipts.append({"batch":b,"query":t,"past":p,"pass_id":k,"max_abs":errors})
    raw=Path(dest).read_bytes()
    return {"schema":"zeref-hf-loop46-pass-shadow/v1","source_sha256":HF_SHA256,"source_revision":HF_REVISION,"onnx_sha256":hashlib.sha256(raw).hexdigest(),"bytes":len(raw),"opset":17,"cases":receipts,"max_absolute":max(v for r in receipts for v in r["max_abs"].values()),"production_routed":False,"durable_writes":0,"scope":"single shared pass kernel only; browser controller and integrated native export not implemented"}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("chunks");p.add_argument("output");a=p.parse_args()
    receipt=export(Path(a.chunks),Path(a.output));Path(a.output+".receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps(receipt,indent=2))
