"""Actual native Engine.tokens and scoped dynamic read proof, no normal routing."""
import argparse,json
from pathlib import Path
import torch
from rawrphos.inference.engine import Engine
from beastbox.zeref_synaptic_consolidation import PhaseMemoryRead
from scripts.zeref_synaptic_experiment import PIN,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep
from scripts.zeref_synaptic_phase_memory import fit

def run(a):
 e=Engine(a.checkpoint,threads=2,max_new_tokens=8,expected_sha256=PIN);e.model.requires_grad_(False);d=prep(e,347,16);rows,sp,qp,t,h0,h1,w,g,sim=d;states,v=fit(e,d);k=(w@states.reshape(16,-1)).reshape(16,2,256);values=(w@v.reshape(16,-1)).reshape(16,2,256);source=sha(canonical([{'prompt':p,'target':r['answer']} for p,r in zip(sp,rows)]));gold=json.loads(Path(a.reference).read_text())['full_verbatim'];raw=[]
 for arm in ('authentic','zero'):
  for i in range(4):
   x=values[i:i+1] if arm=='authentic' else torch.zeros_like(values[i:i+1]);mem=PhaseMemoryRead(k[i:i+1],x,g[i:i+1],'owner','TAUGHT',source);reply=''.join(e.tokens(qp[i],max_tokens=8,temperature=0,repetition_penalty=1,no_repeat_ngram=0,condition54=[0.]*62,context_memory=mem));expected=next(q['reply_verbatim'] for q in gold if q['arm']==arm and q['prompt']==qp[i]);assert reply==expected,(reply,expected);raw.append({'arm':arm,'prompt':qp[i],'reply_verbatim':reply,'expected_verbatim':expected,'target':rows[i]['answer'],'exact_parity':True})
 s={'pin':PIN,'actual_engine_verbatim_parity':'8/8','records':raw,'production_changed':False,'scope':'explicit local owner TAUGHT memory, not normal serving'};Path(a.output).write_bytes(canonical(s)+b'\n');print(s,flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('reference');p.add_argument('output');run(p.parse_args())
