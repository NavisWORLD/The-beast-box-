"""Export and verify only the experimental context-residual native decoder head.
The full production ONNX and pinned browser contract are deliberately untouched.
"""
import argparse, json, math
from pathlib import Path
import torch
import torch.nn.functional as F
import onnxruntime as ort
from safetensors.torch import load_file
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,FORMS,design,extract,canonical,sha

class Head(torch.nn.Module):
    def __init__(self,m):super().__init__();self.norm=m.norm;self.register_buffer('token_weight',m.token.weight.detach().clone())
    def forward(self,h,r):
        radius=.5*h.norm(dim=-1,keepdim=True);r=r*(radius/r.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.);return self.norm(h+r)@self.token_weight.T

def main(a):
    e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);m=e.model;m.requires_grad_(False);tok=e.tokenizer;out=Path(a.output);out.mkdir(parents=True,exist_ok=False);data=design(tok,71);r=data['held'];sp=['user: '+FORMS[4].format(name=x['identity'])+'\nassistant:' for x in r];qp=['user: '+FORMS[5].format(name=x['identity'])+'\nassistant:' for x in r];mem=load_file(str(Path(a.support)/'support.safetensors'));k,v=mem['keys'],mem['values'];df={i:sum(i in s for s in [set(tok.encode(p)) for p in sp]) for i in set.union(*[set(tok.encode(p)) for p in sp])}
    def key(p):
        q=torch.zeros(tok.vocab_size)
        for i in set(tok.encode(p))&df.keys():q[i]=math.log(len(r)/df[i])
        return F.normalize(q,dim=0)
    q=torch.stack([key(p) for p in qp]);sim=q@k.T;top=sim.topk(2,dim=-1).values;g=((top[:,0]>=.15)&(top[:,0]-top[:,1]>=.03)).float()[:,None];res=g*((sim/.05).softmax(-1)@v)
    data=[];native=[];support_hash=sha(canonical([{'prompt':p,'target':i['answer'],'source':'TAUGHT'} for p,i in zip(sp,r)]))
    with torch.no_grad():
        for i in range(8):
            x,_,fast,_,_,_=extract(e,qp[i]);h=x+torch.sigmoid(m.hebbian.gate_logit)*m.hebbian.out(fast);data.append(h);o=m(torch.tensor([tok.encode(qp[i],add_bos=True)]),condition54=torch.zeros(1,62),context_memory=ContextMemoryRead(res[i:i+1],'owner','TAUGHT',support_hash))['logits'][0,-1];native.append(o)
        hidden=torch.stack(data);res=res[:8];gold=torch.stack(native);head=Head(m).eval();y=head(hidden,res);assert torch.allclose(y,gold,atol=5e-5,rtol=1e-5)
    torch.onnx.export(head,(hidden,res),str(out/'head.onnx'),input_names=['hidden','residual'],output_names=['logits'],opset_version=17,dynamo=False)
    sess=ort.InferenceSession(str(out/'head.onnx'),providers=['CPUExecutionProvider']);z=torch.from_numpy(sess.run(None,{'hidden':hidden.numpy(),'residual':res.numpy()})[0]);err=float((z-gold).abs().max());assert err<1e-4 and torch.equal(z.argmax(-1),gold.argmax(-1));fixture={'hidden':hidden.tolist(),'residual':res.tolist(),'gold':gold.tolist(),'targets':[x['answer'] for x in r[:8]],'argmax':gold.argmax(-1).tolist()};(out/'fixture.json').write_bytes(canonical(fixture));s={'pin':PIN,'scope':'experimental decoder head from actual native hidden; not full model ONNX','onnx_sha256':sha((out/'head.onnx').read_bytes()),'fixture_sha256':sha((out/'fixture.json').read_bytes()),'native_onnx_max_logit_error':err,'argmax_parity':'8/8','production_changed':False};(out/'summary.json').write_bytes(canonical(s));print(s)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('support');p.add_argument('output');main(p.parse_args())
