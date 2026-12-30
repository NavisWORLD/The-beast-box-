"""Disposable matched corrective probe: exact output source versus ordinary, shared English anchor."""
import gzip,hashlib,json,random,time,torch
from pathlib import Path
from torch.nn import functional as F
from zeref_scale50_experiment import source,losses,INSTRUCT,encode,sha
from zeref_native_instruct_pack import validate
from rawrphos.training.checkpoint import load_checkpoint
from rawrphos.architecture.model import grow_width
from rawrphos.architecture.generation import generate
root=Path('.');torch.set_num_threads(4);torch.manual_seed(73041)
m=load_checkpoint(root/'accepted-checkpoint',load_training_state=False,expected_checkpoint_sha256='d4c0bb79cc24f187ab5139bf669ebe856b515c26cca42e959e19953b1ec70ea9')
tok=m['tokenizer'];parent=m['model'];base=source(root);exact=validate(root);raw=(root/'english-train.jsonl.gz').read_bytes();assert sha(raw)=="a1ac229612f9abb9201bcc43381a75b0af2acbeaf7519a8d53979a3c44888757"
english=[json.loads(l) for l in gzip.decompress(raw).splitlines()];held=[json.loads(l) for l in (root/'evidence/zeref-english-001/clarity-heldout.jsonl').read_text().splitlines()][:8]
assert not {r['row_sha256'] for r in english}&{r['row_sha256'] for r in held}
rng=random.Random(73041);sched=[dict(usual=[rng.randrange(len(base)),rng.randrange(len(base))],corrective=rng.randrange(len(exact)),english=rng.randrange(len(english))) for _ in range(128)]
out=root/'exact-correction-pilot';out.mkdir();(out/'plan.json').write_text(json.dumps({'seed':73041,'checkpoint':m['metadata']['checkpoint_sha256'],'schedule':sched,'english_train_sha256':sha(raw),'heldout_prompts':INSTRUCT,'loss':'mean two chat rows + .25 public English NLL; correct replaces second row every other update; actual 50M both arms'},indent=2))
def english_loss(model,text):
 ids=tok.encode(text,add_bos=True)[:65];x=torch.tensor([ids[:-1]]);y=torch.tensor([ids[1:]])
 return F.cross_entropy(model(x)['logits'].transpose(1,2),y)
@torch.no_grad()
def evaluate(model,arm,stage,emit):
 model.eval();n=0
 for q,a in INSTRUCT:
  ids=torch.tensor([tok.encode('user: '+q+'\nassistant:',add_bos=True)])
  r=tok.decode([v for v,_ in generate(model,ids,max_new_tokens=12,temperature=0,eos_token_id=tok.eos_id,use_cache=True,repetition_penalty=1.15,no_repeat_ngram=3,vocab_limit=tok.vocab_size)])
  ok=r.strip().casefold()==a.casefold();n+=ok
  emit(dict(kind='instruction',arm=arm,stage=stage,prompt=q,target=a,reply=r,exact=ok))
 total=0;nt=0
 for text in held:
  ids=tok.encode(text['text'],add_bos=True)[:128];x=torch.tensor([ids[:-1]]);y=torch.tensor([ids[1:]]);total+=float(F.cross_entropy(model(x)['logits'].transpose(1,2),y,reduction='sum'));nt+=y.numel()
 s=dict(kind='summary',arm=arm,stage=stage,instruction_exact=n,denom=len(INSTRUCT),english_nll=total/nt,english_tokens=nt);emit(s);print(s,flush=True)
for arm in ['ordinary_english','exact_english']:
 model,_=grow_width(parent,1117);optimizer=torch.optim.AdamW(model.parameters(),lr=3e-5,weight_decay=.01);prior='0'*64
 with (out/(arm+'.jsonl')).open('x') as f:
  def emit(row):
   global prior
   row=dict(row,previous_sha256=prior);prior=sha(json.dumps(row,sort_keys=True,separators=(',',':')).encode());row['entry_sha256']=prior;f.write(json.dumps(row,sort_keys=True)+'\n');f.flush()
  evaluate(model,arm,'baseline',emit)
  for i,s in enumerate(sched):
   model.train();optimizer.zero_grad(set_to_none=True)
   batch=[(base[j][0],base[j][1]) for j in s['usual']]
   intervention=arm=='exact_english' and i%2==0
   if intervention:
    r=exact[s['corrective']];batch[1]=(r['user'],r['assistant'])
   ce=losses(model,tok,batch).mean();en=english_loss(model,english[s['english']]['text']);loss=ce+.25*en;loss.backward()
   gn=float(torch.nn.utils.clip_grad_norm_(model.parameters(),1,error_if_nonfinite=True));optimizer.step()
   emit(dict(kind='update',arm=arm,i=i,usual=s['usual'],corrective=s['corrective'] if intervention else None,english_row_sha256=english[s['english']]['row_sha256'],chat_ce=float(ce.detach()),english_ce=float(en.detach()),grad_norm=gn,chat_positions=sum(len(encode(tok,q,a)[0]) for q,a in batch),durable_writes=0))
   if i+1 in [64,128]:evaluate(model,arm,f'after_{i+1}',emit)
  emit(dict(kind='end',arm=arm,updates=128))
 del model,optimizer
