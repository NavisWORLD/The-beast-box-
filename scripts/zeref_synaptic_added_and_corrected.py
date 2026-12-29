"""Append new explicitly taught support memories, then correct eight old labels.
No global model optimizer or deletion of history; actual native full decoding.
Shows retrieval-bank new acquisition/interference separate from weight learning.
"""
import argparse
from pathlib import Path
import torch
from rawrphos.inference.engine import Engine
from scripts.zeref_synaptic_experiment import PIN,design,canonical,sha
from scripts.zeref_synaptic_sequence_dev import prep
from scripts.zeref_synaptic_phase_memory import fit,eval_run,capture

def subset(d,a,b):
 rows,sp,qp,t,h0,h1,w,g,sim=d
 return (rows[a:b],sp[a:b],qp[a:b],t[a:b],h0[a:b],h1[a:b],w[a:b,a:b],g[a:b],sim[a:b,a:b])

def run(e,seed,out):
 out.mkdir(parents=True,exist_ok=False);d0=prep(e,seed,16);old_mem=fit(e,d0);old,raw0=eval_run(e,d0,old_mem,.05,('authentic',));print('OLD',old,flush=True)
 d=prep(e,seed,32);assert [r['identity'] for r in d0[0]]==[r['identity'] for r in d[0][:16]];new_mem=fit(e,subset(d,16,32));mem=(torch.cat((old_mem[0],new_mem[0])),torch.cat((old_mem[1],new_mem[1])));added,raw1=eval_run(e,d,mem,.05,('authentic',));print('APPENDED',added,flush=True)
 rows,sp,qp,t,h0,h1,w,g,sim=d;old_rows=[dict(r) for r in rows];old_hash=sha(canonical(old_rows));replacement=design(e.tokenizer,seed)['wash'][:8];newrows=[dict(r) for r in rows];newt=t.clone();newh1=h1.clone()
 for i,r in enumerate(replacement):
  newrows[i]['answer']=r['answer'];newrows[i]['token']=r['token'];newt[i]=r['token'];ids=e.tokenizer.encode(sp[i],add_bos=True)+[r['token']];_,h=capture(e.model,ids);newh1[i]=h[0]
 d2=(newrows,sp,qp,newt,h0,newh1,w,g,sim);changed=fit(e,subset(d2,0,8));after_mem=(torch.cat((changed[0],mem[0][8:])),torch.cat((changed[1],mem[1][8:])));assert torch.equal(after_mem[1][8:],mem[1][8:]);corrected,raw2=eval_run(e,d2,after_mem,.05);print('CORRECTED',corrected,flush=True)
 a=[r for r in raw1 if r['arm']=='authentic'];c=[r for r in raw2 if r['arm']=='authentic'];s={'seed':seed,'temperature':.05,'old_full_exact':old['authentic']['full_exact'],'old_n':16,'old_after_add_full_exact':sum(r['full_exact'] for r in a[:16]),'new_full_exact':sum(r['full_exact'] for r in a[16:]),'new_n':16,'corrected_new_full_exact':sum(r['full_exact'] for r in c[:8]),'correction_n':8,'old_target_intrusion':sum(c[i]['reply_verbatim'].strip()==old_rows[i]['answer'].strip() for i in range(8)),'unchanged_full_exact':sum(r['full_exact'] for r in c[8:]),'unchanged_n':24,'unchanged_latents_bit_exact':True,'old_support_sha':old_hash,'new_support_sha':sha(canonical(newrows)),'controls':corrected,'production_changed':False,'scope':'append-and-replace explicit support read bank; no global optimizer; correction queries diagnostic only'};(out/'summary.json').write_bytes(canonical(s)+b'\n');(out/'raw.json').write_bytes(canonical({'pre_append':raw0,'post_append':raw1,'post_corrected':raw2,'old_support':old_rows,'new_support':newrows})+b'\n');print('DONE',s,flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('output');a=p.parse_args();e=Engine(a.checkpoint,threads=2,expected_sha256=PIN);e.model.requires_grad_(False);run(e,389,Path(a.output))
