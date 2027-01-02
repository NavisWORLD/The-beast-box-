"""Owner-scoped C140 retention read graph, separate from canonical serving.
No native architecture/tensor replacement; actual ONNX CPU parity and
read/fast-state transparency on the existing post-Hebbian boundary.
"""
import os,argparse,json,math,hashlib
from pathlib import Path
from dataclasses import dataclass
import numpy as np
import torch
import torch.nn.functional as F
from safetensors.torch import load_file
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import hash_file,parameter_hash
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from beastbox.zeref_isolated_association_read import IsolatedAssociationRead
from beastbox.zeref_staged_association_read import requested_definition,select_requested
from beastbox.zeref_retention_v1 import WIDTH
from zeref_onnx_export import Step,_hebbian_forward_for_export,rawrphos_model
PIN='d7ae865be44169a1a4b5e483d3a57e994b0f4edd14bf401b496b873fa2797856'
SUPPORT='775512bb9ec490d2a49b7b2db1c4955d57ffe0289513e5c8e75ea1c2faea4350'

@dataclass(frozen=True)
class ExportRead(ContextMemoryRead):
    W:torch.Tensor|None=None
    b:torch.Tensor|None=None
    index:torch.Tensor|None=None
    active:torch.Tensor|None=None
    def apply(self,hidden):
        h=hidden[:,-1,:];u=F.normalize(h,dim=-1)
        raw=(torch.bmm(u.unsqueeze(1),self.W[self.index]).squeeze(1)+self.b[self.index])*h.norm(dim=-1,keepdim=True)
        radius=.5*h.norm(dim=-1,keepdim=True)
        r=raw*(radius/raw.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)
        # Double cap reproduces existing ContextMemoryRead, no mutation.
        r=r*(radius/r.norm(dim=-1,keepdim=True).clamp_min(1e-9)).clamp(max=1.)
        last=torch.where(self.active[:,None],h+r,h)
        return torch.cat((hidden[:,:-1,:],last[:,None,:]),dim=1)

class PortableStep(torch.nn.Module):
    def __init__(self,model,state):
        super().__init__();self.m=model;self.L=model.config.n_layers;d=model.token.weight.shape[1]
        for k,v in state.items():self.register_buffer(k,v)
        gen=torch.Generator().manual_seed(WIDTH)
        self.register_buffer('feature_projection',torch.randn((2,d,WIDTH),generator=gen))
        self.n=state['carrier'].shape[0]
    def forward(self,ids,pk,pv,ps,fast,condition62,memory_term_ids,memory_enable):
        # memory_term_ids is the one explicit requested term's two native
        # token IDs, never answer IDs. Absent/invalid scope uses pair [0,0].
        w=self.m.token.weight
        x=F.normalize(w[memory_term_ids]-w.mean(0),dim=-1)
        x=F.normalize(torch.cos(math.sqrt(w.shape[1])*(x[:,0]@self.feature_projection[0]+x[:,1]@self.feature_projection[1])),dim=-1)
        energy=((x@self.projector)*x).sum(-1);coordinates=x@self.dual
        index=coordinates.abs().argmax(-1)
        onehot=F.one_hot(index,num_classes=self.n).to(x)
        dominant=(coordinates*onehot).sum(-1)
        active=(energy>.5)&(dominant>=.9)&((coordinates-onehot).abs().amax(-1)<=.35)&(memory_enable>0.5)&(memory_term_ids>=4).all(-1)
        mask=torch.ones((1,pk.shape[3]),dtype=torch.bool)
        past=[{'key':pk[i],'value':pv[i],'state':ps[i],'key_mask':mask} for i in range(self.L)]
        past[-1]['hebbian_fast']=fast
        read=ExportRead(torch.zeros((1,w.shape[1])), 'owner','TAUGHT',SUPPORT,W=self.carrier,b=self.bias,index=index,active=active)
        out=self.m(ids,past_key_values=past,use_cache=True,condition54=condition62,context_memory=read)
        c=out['past_key_values']
        return out['logits'][:,-1].float(),torch.stack([r['key'] for r in c]),torch.stack([r['value'] for r in c]),torch.stack([r['state'] for r in c]),c[-1]['hebbian_fast'],active

def main(a):
    torch.manual_seed(1402027);torch.set_num_threads(4);torch.use_deterministic_algorithms(True)
    os.environ.setdefault('RAWRPHOS_KIT_LAYERS','1')
    mfest=json.loads((a.candidate/'association-manifest.json').read_text());path=a.candidate/'association.safetensors'
    assert mfest['scope']=='owner' and mfest['label']=='TAUGHT' and mfest['base_checkpoint_sha256']==PIN and mfest['support_sha256']==SUPPORT and mfest['criteria']['semantic_met']
    assert hash_file(path)==mfest['carrier_sha256'] and not mfest['production_routed']
    state=load_file(str(path));assert {k:list(v.shape) for k,v in state.items()}==mfest['shapes']
    assert all(torch.isfinite(v).all() for v in state.values())
    engine=Engine(a.checkpoint,max_new_tokens=24,threads=4,expected_sha256=PIN);m=engine.model.eval();m.requires_grad_(False);tok=engine.tokenizer
    assert parameter_hash(m)==mfest['base_parameter_hash']
    L,H,D,S,N=m.config.n_layers,m.config.n_heads,m.config.d_model//m.config.n_heads,m.state_width,m.config.hebbian_dim
    wrap=PortableStep(m,state).eval()
    def pair(prompt):
        term=requested_definition(prompt)
        ids=tok.encode(' '+term) if term else []
        return list(ids[:2]) if len(ids)>=2 else [ids[0],ids[0]] if ids else [0,0]
    def inputs(ids,pair_ids,enabled,condition=None,cache=None):
        if cache is None:cache=[torch.zeros(L,1,H,0,D),torch.zeros(L,1,H,0,D),torch.zeros(L,1,0,S),torch.zeros(1,N,N)]
        return (torch.tensor([ids],dtype=torch.int64),*cache,torch.zeros(1,62) if condition is None else condition,torch.tensor([pair_ids],dtype=torch.int64),torch.tensor([float(enabled)]))
    a.out.mkdir(parents=True,exist_ok=False); graph=a.out/'zeref-c140-retention-owner-shadow.onnx'
    example=inputs([1,5,9],pair('user: What does caterpillar mean?\nassistant:'),True)
    # Trace with a non-empty native cache exactly as canonical exporter; prefill
    # zero-length and one-token decode are independently checked below.
    with torch.no_grad():
        raw=m(torch.tensor([[1,5,9]]),use_cache=True)['past_key_values']
        cache=[torch.stack([x['key'] for x in raw]),torch.stack([x['value'] for x in raw]),torch.stack([x['state'] for x in raw]),raw[-1]['hebbian_fast']]
        ex=inputs([7,8,9,10],example[-2][0].tolist(),True,cache=cache)
        original=rawrphos_model.HebbianFastWeights.forward;rawrphos_model.HebbianFastWeights.forward=_hebbian_forward_for_export
        try:torch.onnx.export(wrap,ex,str(graph),input_names=['ids','pk','pv','ps','fast','condition62','memory_term_ids','memory_enable'],output_names=['logits','nk','nv','ns','nfast','memory_active'],dynamic_axes={'ids':{1:'T'},'pk':{3:'S'},'pv':{3:'S'},'ps':{2:'S'},'nk':{3:'S1'},'nv':{3:'S1'},'ns':{2:'S1'}},opset_version=17,dynamo=False)
        finally:rawrphos_model.HebbianFastWeights.forward=original
    import onnx,onnxslim,onnxruntime as ort
    onnx.save(onnxslim.slim(onnx.load(str(graph))),str(graph))
    so=ort.SessionOptions();so.intra_op_num_threads=1;sess=ort.InferenceSession(str(graph),so,providers=['CPUExecutionProvider'])
    names=['ids','pk','pv','ps','fast','condition62','memory_term_ids','memory_enable']
    def run_ort(args):
        return sess.run(None,{k:v.detach().cpu().numpy() for k,v in zip(names,args)})
    plan=json.loads(a.plan.read_text());rows=sum(plan['plan'].values(),[])
    scores=[]
    with torch.no_grad():
        # Compare prefill and decode with both routes, and establish that
        # read activation cannot alter the canonical fast/KV/state cache.
        for row in rows:
            q=row['queries'][0];term=pair(q);ids=tok.encode(q,add_bos=True)
            code,active,peak=select_requested(m.token.weight,term,state['projector'],state['dual']) if term!=[0,0] else (torch.zeros(len(state['bias'])),False,0.)
            r=IsolatedAssociationRead(torch.zeros(1,m.token.weight.shape[1]),'owner','TAUGHT',SUPPORT,weights=(state['carrier'],state['bias']),code=code,active=active)
            zero=torch.zeros(1,62);cond=torch.linspace(-.5,.5,62)[None,:]
            for c in (zero,cond):
                a0=inputs(ids,term,False,c);a1=inputs(ids,term,True,c)
                base=Step(m)(*a0[:-2]);direct=m(a1[0],condition54=c,context_memory=r)['logits'][:,-1].float()
                p0=run_ort(a0);p1=run_ort(a1)
                d0=float(np.max(np.abs(p0[0]-base[0].numpy())));d1=float(np.max(np.abs(p1[0]-direct.numpy())))
                delta=float(np.max(np.abs(p1[0]-p0[0])));cache_diff=max(float(np.max(np.abs(x-y))) for x,y in zip(p0[1:5],p1[1:5]))
                assert d0<=2e-4 and d1<=2e-4 and cache_diff==0 and not bool(p0[5][0]) and bool(p1[5][0])==active
                # Decode at nonempty cache (including Hebbian state).
                token=int(np.argmax(p1[0][0]));cache=[torch.from_numpy(x) for x in p1[1:5]]
                dargs=inputs([token],term,True,c,cache);expected=wrap(*dargs);actual=run_ort(dargs)
                dd=float(np.max(np.abs(actual[0]-expected[0].numpy())));assert dd<=2e-4
                scores.append(dict(name=row['name'],role=row['role'],active=active,peak=peak,alpha0_logit_max=d0,active_logit_max=d1,active_shift=delta,cache_max=cache_diff,decode_logit_max=dd,condition_nonzero=bool(c.abs().sum())))
        # Real greedy autoregression on declared held-out queries, no
        # teacher/retrieval/forced answer or token table.
        generations=[]
        for role in ('taught','wash','interference','control'):
            row=next(r for r in rows if r['role']==role)
            for q in (row['queries'][0],row['secondary_queries'][0]):
                term=pair(q);ids=tok.encode(q,add_bos=True)
                code,active,_=select_requested(m.token.weight,term,state['projector'],state['dual'])
                for enable in (False,True):
                    read=IsolatedAssociationRead(torch.zeros(1,m.token.weight.shape[1]),'owner','TAUGHT',SUPPORT,weights=(state['carrier'],state['bias']),code=code,active=active,alpha=float(enable))
                    expected=engine.complete(q,temperature=0,seed=1402027,max_tokens=24,repetition_penalty=1.,no_repeat_ngram=0,context_memory=read)
                    args=inputs(ids,term,enable);gen=[]
                    for j in range(24):
                        o=run_ort(args);lg=o[0][0].copy();lg[tok.vocab_size:]=-np.inf
                        t=int(np.argmax(lg));gen.append(t)
                        if t==tok.eos_id:break
                        args=inputs([t],term,enable,cache=[torch.from_numpy(x) for x in o[1:5]])
                    actual=tok.decode(gen)
                    assert actual==expected,(role,enable,q,expected,actual)
                    generations.append(dict(role=role,query=q,enabled=enable,native=expected,onnx=actual,exact=True))
    assert parameter_hash(m)==mfest['base_parameter_hash'] and hash_file(a.checkpoint/'model.safetensors')==PIN
    report=dict(schema='cst-retention-owner-portable-shadow/v1',pin=PIN,scope='owner',graph_sha256=hash_file(graph),carrier_sha256=mfest['carrier_sha256'],support_sha256=SUPPORT,probes=scores,generations=generations,zero_gain_tokens_exact=True,zero_gain_logit_tolerance=2e-4,cache_unchanged=True,base_unchanged=True,production_routed=False,wasm_parity=False)
    (a.out/'portable-parity.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PORTABLE_PROOF',json.dumps({k:v for k,v in report.items() if k not in ('probes','generations')}),len(scores),len(generations),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('checkpoint','candidate','plan','out'):p.add_argument('--'+key,type=Path,required=True)
    main(p.parse_args())
