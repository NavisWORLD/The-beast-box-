"""Actual C132 full-prefix shadow; no upload, no teacher, no persistent writes."""
from pathlib import Path
import argparse,hashlib,json,torch
from rawrphos.training.checkpoint import load_checkpoint,parameter_hash
try:
    from beastbox.zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar,HF_REVISION,HF_SHA256
except ModuleNotFoundError:
    from zeref_hf_loop46 import HuggingFaceLoop46,load_hf_sidecar,HF_REVISION,HF_SHA256
PIN="e7350f7288c0031cadbba1b56e5e461fdc787c2405789a7b32710a864cfdf069"
PANEL=[
 ("What type of food grows on an apricot tree?","apricot"),
 ("What kind of animal is a rabbit?","mammal"),
 ("What do you call a frozen puddle?","ice"),
 ("What instrument has black and white keys?","piano"),
 ("What is a container used to boil water?","kettle"),
 ("What do bees collect from flowers?","nectar"),
 ("What do we call water falling from clouds?","rain"),
 ("Which object helps tell time?","clock"),
]
def canonical(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
p=argparse.ArgumentParser();p.add_argument("checkpoint");p.add_argument("chunks");p.add_argument("journal");args=p.parse_args()
torch.set_num_threads(2)
torch.manual_seed(73603)
b=load_checkpoint(Path(args.checkpoint),expected_checkpoint_sha256=PIN,load_training_state=False)
m=b['model'];tok=b['tokenizer'];m.eval().requires_grad_(False);before=parameter_hash(m)
side=HuggingFaceLoop46(m,load_hf_sidecar(args.chunks)).eval().requires_grad_(False)
scores={};head="0"*64
with open(args.journal,"x") as f,torch.inference_mode():
 def emit(d):
  global head
  d=dict(d,previous_sha256=head);head=hashlib.sha256(canonical(d)).hexdigest();d["entry_sha256"]=head
  f.write(json.dumps(d,sort_keys=True)+"\n");f.flush()
 for mode in ('none','fixed','hard','soft'):
  count=0
  for q,target in PANEL:
   ids=tok.encode("user: "+q+"\nassistant:",add_bos=True);generated=[];execs=[];depths=[]
   for _ in range(12):
    r=side.native_forward(m,torch.tensor([ids+generated]),mode=mode,fixed_passes=2 if mode=="fixed" else None)
    logit=r['logits'][0,-1].clone();receipt=r['telemetry'][-2]
    execs.append(receipt['executed_passes']);depths.append(receipt.get('mean_k',receipt.get('expected_k')))
    logit[:2]=-torch.inf
    if not generated:logit[tok.eos_id]=-torch.inf
    for t in set(generated):logit[t]=logit[t]/1.15 if logit[t]>0 else logit[t]*1.15
    t=int(logit.argmax())
    if t==tok.eos_id:break
    generated.append(t)
   reply=tok.decode(generated);hit=target in reply.lower();count+=hit
   emit(dict(mode=mode,question=q,target=target,reply_verbatim=reply,token_ids=generated,logit_calls=len(execs),executed_passes=execs,mean_depths=depths,label_hit=hit,durable_writes=0))
   print(mode,q,repr(reply),hit,flush=True)
  scores[mode]=count
 assert parameter_hash(m)==before
 emit(dict(kind="summary",scores=scores,pin=PIN,base_hash=before,exact_restoration=True,source_sha256=HF_SHA256,source_revision=HF_REVISION,base_parameters=m.parameter_count(),sidecar_parameters=sum(p.numel() for p in side.parameters()),durable_writes=0,production_routed=False))
print(scores,head,flush=True)
