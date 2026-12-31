"""Shadow split of the actual pinned native mouth around its pre-Hebbian hook.

No release, manifest, model placement or default route is changed.
The existing monolithic native graph remains the public rollback path.
"""
from __future__ import annotations
import argparse,hashlib,json
from pathlib import Path
from typing import List,Tuple
import torch
from torch import nn
from torch.nn import functional as F
try:
    from models.rawrphos.training.checkpoint import load_checkpoint
except ModuleNotFoundError:
    from rawrphos.training.checkpoint import load_checkpoint

@torch.jit.script
def scan(fast:torch.Tensor,q:torch.Tensor,k:torch.Tensor,v:torch.Tensor,
         decay:float,rate:float)->Tuple[torch.Tensor,torch.Tensor]:
    # Identical recurrence to scripts/zeref_onnx_export.py hebbian_scan.
    reads:List[torch.Tensor]=[]
    for i in range(q.shape[1]):
        reads.append(torch.einsum('bij,bj->bi',fast,q[:,i]))
        fast=decay*fast+rate*torch.einsum('bi,bj->bij',v[:,i],k[:,i])
        fast=fast/torch.norm(fast.flatten(1),2.0,-1).clamp(min=1.0)[:,None,None]
    return torch.stack(reads,1),fast

class Pre(nn.Module):
    def __init__(self,m):
        super().__init__();self.m=m
    def forward(self,ids,pk,pv,ps,condition62):
        mask=torch.ones((1,pk.shape[3]),dtype=torch.bool,device=ids.device)
        past=[{"key":pk[i],"value":pv[i],"state":ps[i],"key_mask":mask} for i in range(46)]
        # Dead outputs from the normal head are removed from the split graph.
        # Captured tensors come from the real native base hook, not a duplicate
        # implementation of the 46 blocks.
        past[-1]["hebbian_fast"]=pk.new_zeros((1,32,32))
        captured=[]
        def hook(h,s):captured.append((h,s));return h,{}
        out=self.m(ids,condition54=condition62,past_key_values=past,use_cache=True,loop46=hook)
        h,s=captured[0];c=out["past_key_values"]
        return h,s,torch.stack([x["key"] for x in c]),torch.stack([x["value"] for x in c]),torch.stack([x["state"] for x in c])

class Post(nn.Module):
    def __init__(self,m):
        super().__init__();self.hebbian=m.hebbian;self.norm=m.norm;self.token=m.token
    def forward(self,h,fast):
        a=self.hebbian;hn=a.norm(h)
        q=torch.tanh(a.q(hn));k=torch.tanh(a.k(hn));v=torch.tanh(a.v(hn))
        reads,nf=scan(fast,q,k,v,float(a.decay),float(a.rate))
        out=h+torch.sigmoid(a.gate_logit)*a.out(reads)
        return F.linear(self.norm(out),self.token.weight)[:,-1].float(),nf

def filesha(p):
    d=hashlib.sha256()
    with Path(p).open('rb') as f:
        for s in iter(lambda:f.read(1<<20),b''):d.update(s)
    return d.hexdigest()

def export(checkpoint,pin,out):
    import onnx
    torch.set_num_threads(2)
    bundle=load_checkpoint(Path(checkpoint),expected_checkpoint_sha256=pin,load_training_state=False)
    m=bundle['model'].eval()
    if (m.config.n_layers,m.config.d_model,m.config.n_heads,m.state_width,m.cond_width,m.config.hebbian_dim)!=(46,256,4,54,62,32):raise ValueError('unexpected native house')
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    args=(torch.tensor([[4,5,6]]),torch.zeros(46,1,4,2,64),torch.zeros(46,1,4,2,64),torch.zeros(46,1,2,54),torch.zeros(1,62))
    pre=out/'native-pre-loop.onnx';post=out/'native-post-loop.onnx'
    torch.onnx.export(Pre(m).eval(),args,str(pre),opset_version=17,input_names=['ids','pk','pv','ps','condition62'],output_names=['h0','s0','nk','nv','ns'],dynamic_axes={'ids':{1:'query'},'pk':{3:'past'},'pv':{3:'past'},'ps':{2:'past'},'h0':{1:'query'},'s0':{1:'query'},'nk':{3:'total'},'nv':{3:'total'},'ns':{2:'total'}},do_constant_folding=True)
    onnx.checker.check_model(str(pre))
    torch.onnx.export(Post(m).eval(),(torch.randn(1,3,256),torch.zeros(1,32,32)),str(post),opset_version=17,input_names=['h','fast'],output_names=['logits','nf'],dynamic_axes={'h':{1:'query'}},do_constant_folding=True)
    onnx.checker.check_model(str(post))
    r={'schema':'zeref-hf-loop46-split-shadow/v1','checkpoint':pin,'base_parameters':m.parameter_count(),'graphs':{p.name:{'bytes':p.stat().st_size,'sha256':filesha(p)} for p in (pre,post)},'opset':17,'production_routed':False,'durable_writes':0}
    (out/'export-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r,indent=2),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('sha256');p.add_argument('out');a=p.parse_args();export(a.checkpoint,a.sha256,a.out)
