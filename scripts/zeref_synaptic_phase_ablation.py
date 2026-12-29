"""Matched phase continuation ablation, same locked support and test seeds.
Prefill-only uses the same learned first latent; no memory after prefill.
"""
import argparse
from pathlib import Path
import torch
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import ContextMemoryRead
from scripts.zeref_synaptic_experiment import PIN,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep
from scripts.zeref_synaptic_phase_memory import fit,capture

def run(e,seed,out):
 d=prep(e,seed,16);rows,sp,qp,t,h0,h1,w,g,sim=d;states,v=fit(e,d);m=e.model;tok=e.tokenizer;mem=g*(w@v[:,0]);source=sha(canonical([{'prompt':p,'target':r['answer']} for p,r in zip(sp,rows)]));raw=[]
 with torch.no_grad():
  for i,p in enumerate(qp):
   past=None;tokens=[];ids=tok.encode(p,add_bos=True)
   for j in range(8):
    o,h=capture(m,ids,past);past=o['past_key_values'];z=(m.norm(ContextMemoryRead(mem[i:i+1],'owner','TAUGHT',source).apply(h[:,None])[:,0])@m.token.weight.T)[0] if j==0 else o['logits'][0,-1];nxt=int(z.argmax());
    if nxt==tok.eos_id:break
    tokens.append(nxt);ids=[nxt]
   reply=tok.decode(tokens);raw.append({'prompt':p,'target':rows[i]['answer'],'reply_verbatim':reply,'first_correct':bool(tokens and tokens[0]==int(t[i])),'full_exact':reply.strip()==rows[i]['answer'].strip(),'eos':nxt==tok.eos_id})
 s={'seed':seed,'n':len(rows),'full_exact':sum(x['full_exact'] for x in raw),'first_correct':sum(x['first_correct'] for x in raw),'eos':sum(x['eos'] for x in raw),'full_verbatim':raw,'production_changed':False};(out/f'{seed}.json').write_bytes(canonical(s)+b'\n');print(seed,s['full_exact'],s['first_correct'],s['eos'],flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();out=Path(a.output);out.mkdir(parents=True,exist_ok=False);e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False)
 for seed in (347,349,353):run(e,seed,out)
