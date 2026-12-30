"""Cory Shane Davis / CST. Disposable paired native growth experiment.
No live state, no teacher at eval, no production pin, no external source calls.
Existing TAUGHT train-only curricula and independent support-only random labels.
"""
import argparse, collections, hashlib, json, math, random, time
from pathlib import Path
import torch
from torch.nn import functional as F
from rawrphos.architecture.model import grow_width, checkpoint_sha256, growth_rollback_receipt
from rawrphos.training.checkpoint import load_checkpoint, save_checkpoint, rng_state
from rawrphos.architecture.generation import generate

PIN="d4c0bb79cc24f187ab5139bf669ebe856b515c26cca42e959e19953b1ec70ea9"
PACKS=("zeref-world-onboarding-001","zeref-world-onboarding-002","zeref-sensory-education-001","zeref-talk-repair-129")
SUPPORT=("In the lesson, give the assigned marker for {}.","Complete the ledger entry: the marker assigned to {} is")
QUERY=("Identify the marker belonging to {}.","What did the ledger assign to {}?","Read back the designation for {}.")
INSTRUCT=[("Reply with the number that comes after sixteen.","17"),("If I have six stones and give away two, how many remain?","4"),("Respond with just the opposite of the word 'open'.","closed"),("Copy these letters exactly: JXM.","JXM"),("My notebook is yellow. What color is the notebook?","yellow"),("A lamp has no camera. Can it identify what is in a photograph?","No"),("Is a recording from yesterday a live sensor reading?","No"),("Use one word for frozen water.","ice")]
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,indent=2,sort_keys=True)+"\n")
def source(root):
 out=[]
 for name in PACKS:
  p=root/'evidence'/name; raw=(p/'dialogue.jsonl').read_bytes(); man=json.loads((p/'manifest.json').read_text())
  assert sha(raw)==man['sha256'],name
  rows=[json.loads(l) for l in raw.splitlines()]
  assert len(rows)==man['train_rows'] and all(r['split']=='train' and r['label']=='TAUGHT' and r['license']=='original' for r in rows),name
  out.extend([(r['user'],r['assistant'],name) for r in rows])
 assert len({r[0].casefold() for r in out})==len(out)
 assert not {q.casefold() for q,a in INSTRUCT}&{r[0].casefold() for r in out}
 return out
def plan(seed,rows):
 rng=random.Random(seed)
 names=["Velq"+str(n) for n in rng.sample(range(10000,99999),16)]
 answers=rng.sample(["Q"+str(n) for n in range(11,99)],16)
 pairs=list(zip(names,answers)); taught=pairs[:8];controls=pairs[8:]
 support=[(f.format(n),a) for n,a in taught for f in SUPPORT]
 scored=[(f.format(n),a) for n,a in pairs for f in QUERY]
 assert not set(q for q,a in support)&set(q for q,a in scored)
 assert all(n not in q and n not in a for n,_ in pairs for q,a,_ in rows)
 assert not set(a for n,a in taught)&set(a for n,a in controls)
 return {'seed':seed,'taught':taught,'controls':controls,'support':support,'scored':scored,'train_sources':dict(collections.Counter(r[2] for r in rows)),
 'alpha':.04,'temperature':.5,'lr':3e-5,'targets':'literal free generation, exact case-insensitive stripped output','prompt_format':'user: ...\nassistant:','evidence':'synthetic labels exposed only through support; query templates unseen; no durable Hebbian writes'}
def encode(tok,q,a):
 pre=tok.encode("user: "+q+"\nassistant:",add_bos=True);ans=tok.encode(" "+a,add_eos=True); ids=pre+ans
 return ids[:-1],[-100]*(len(pre)-1)+ans
def losses(m,tok,rows):
 seq=[encode(tok,q,a) for q,a in rows];length=max(len(x) for x,y in seq)
 x=torch.tensor([x+[0]*(length-len(x)) for x,y in seq]); y=torch.tensor([y+[-100]*(length-len(y)) for x,y in seq]);mask=x.ne(0)
 logits=m(x,attention_mask=mask,condition54=None)['logits']
 v=F.cross_entropy(logits.transpose(1,2),y,reduction='none',ignore_index=-100)
 return v.sum(1)/y.ne(-100).sum(1)
@torch.no_grad()
def evaluate(m,tok,p,lang,stage,arm,emit):
 m.eval(); flags=[]
 for i,(n,a) in enumerate(p['taught']+p['controls']):
  swap=(p['taught']+p['controls'])[i^1][1]
  for k,f in enumerate(QUERY):
   q=f.format(n);ls=losses(m,tok,[(q,a),(q,swap)])
   ids=torch.tensor([tok.encode("user: "+q+"\nassistant:",add_bos=True)])
   generated=[x for x,_ in generate(m,ids,max_new_tokens=8,temperature=0,eos_token_id=tok.eos_id,use_cache=True,repetition_penalty=1.15,no_repeat_ngram=3,vocab_limit=tok.vocab_size)]
   reply=tok.decode(generated);exact=reply.strip().casefold()==a.casefold()
   row={'kind':'binding','stage':stage,'arm':arm,'seed':p['seed'],'taught':i<8,'form':k,'identity':n,'query':q,'target':a,'wrong':swap,'reply':reply,'token_ids':generated,'exact':exact,'margin':float(ls[1]-ls[0]),'durable_writes':0}
   emit(row);flags.append(row)
 instr=[]
 for q,a in INSTRUCT:
  ids=torch.tensor([tok.encode("user: "+q+"\nassistant:",add_bos=True)])
  reply=tok.decode([x for x,_ in generate(m,ids,max_new_tokens=10,temperature=0,eos_token_id=tok.eos_id,use_cache=True,repetition_penalty=1.15,no_repeat_ngram=3,vocab_limit=tok.vocab_size)])
  r={'kind':'instruction','seed':p['seed'],'stage':stage,'arm':arm,'query':q,'target':a,'reply':reply,'exact':reply.strip().casefold()==a.casefold()};instr.append(r);emit(r)
 # Read-only official heldout English snippets, first 128 tokens per row, never training.
 total=nt=0
 for text in lang:
  ids=tok.encode(text,add_bos=True)[:128]
  x=torch.tensor([ids[:-1]]);y=torch.tensor([ids[1:]])
  z=m(x)['logits'];total+=float(F.cross_entropy(z.transpose(1,2),y,reduction='sum'));nt+=y.numel()
 margin=[r['margin'] for r in flags if r['taught']]
 s={'kind':'summary','stage':stage,'seed':p['seed'],'arm':arm,'params':m.parameter_count(),'taught':[sum(r['exact'] and r['taught'] and r['form']==f for r in flags) for f in range(3)],'controls':[sum(r['exact'] and not r['taught'] and r['form']==f for r in flags) for f in range(3)],'denom_per_form':8,'mean_margin':sum(margin)/len(margin),'instr_exact':sum(r['exact'] for r in instr),'instr_n':len(instr),'heldout_english_nll':total/nt,'heldout_english_tokens':nt}
 emit(s);print(s,flush=True);return s
def run(root,out,seeds,acq,stages):
 rows=source(root);out.mkdir(parents=True,exist_ok=True)
 lang=[json.loads(l)['text'] for l in (root/'evidence/zeref-english-001/clarity-heldout.jsonl').read_text().splitlines()][:8]
 b=load_checkpoint(root/'accepted-checkpoint',expected_checkpoint_sha256=PIN,load_training_state=False);tok=b['tokenizer'];parent=b['model'].eval()
 n=round((50_000_000-parent.parameter_count())/(parent.config.n_layers*(2*parent.config.d_model+1)))
 for seed in seeds:
  p=plan(seed,rows);dump(out/f'plan-{seed}.json',p)
  for arm in ('base','grown'):
   torch.manual_seed(seed);rng=random.Random(seed);m=type(parent)(parent.config);m.load_state_dict(parent.state_dict())
   if arm=='grown':m,_=grow_width(m,n)
   opt=torch.optim.AdamW(m.parameters(),lr=p['lr'],weight_decay=.01); jr=out/f'{seed}-{arm}.jsonl'
   if jr.exists():raise FileExistsError(jr)
   prior='0'*64
   with jr.open('x') as f:
    def emit(row):
     nonlocal prior
     row=dict(row,previous_sha256=prior);prior=sha(json.dumps(row,sort_keys=True,separators=(',',':')).encode());row['entry_sha256']=prior;f.write(json.dumps(row,sort_keys=True)+'\n');f.flush()
    emit({'kind':'start','parent':PIN,'params':m.parameter_count(),'arm':arm,'seed':seed,'optimizer':'fresh AdamW; prior pin moments not asserted coherent','train_sources':p['train_sources'],'teacher_retrieval_senses_history':'off at evaluation','loop46':'not routed by actual pinned base; no adaptive claim','plan_sha256':sha((out/f'plan-{seed}.json').read_bytes())})
    evaluate(m,tok,p,lang,'baseline',arm,emit)
    def update(i,phase):
     m.train();opt.zero_grad(set_to_none=True)
     ii=[rng.randrange(len(rows)) for _ in range(2)]
     batch=[(rows[j][0],rows[j][1]) for j in ii];l=losses(m,tok,batch).mean();margin=None
     if phase=='acquire' or i%8==0: # train-only replay every eighth interference step; count separately
      j=rng.randrange(4)*2;(a,x),(b,y)=p['taught'][j:j+2];f1,f2=[rng.choice(SUPPORT) for _ in range(2)]
      q1,q2=f1.format(a),f2.format(b)
      ownswap=losses(m,tok,[(q1,x),(q2,y),(q1,y),(q2,x)])
      margin=(ownswap[2:].sum()-ownswap[:2].sum())/2
      alpha=p['alpha']*min(1.,max(0.,(i-2)/16)) if phase=='acquire' else p['alpha']
      l=l+.5*ownswap[:2].mean()+alpha*p['temperature']*F.softplus((math.log(9)-margin)/p['temperature'])
     l.backward();gn=float(torch.nn.utils.clip_grad_norm_(m.parameters(),1,error_if_nonfinite=True));opt.step()
     emit({'kind':'update','phase':phase,'i':i,'arm':arm,'seed':seed,'curriculum_indices':ii,'support_replay':margin is not None,'alpha':alpha if margin is not None else 0.,'loss':float(l.detach()),'margin':float(margin.detach()) if margin is not None else None,'gradient_norm':gn,'durable_writes':0})
    for i in range(acq):update(i,'acquire')
    evaluate(m,tok,p,lang,'immediate',arm,emit)
    for i in range(1,max(stages)+1):
     update(i,'interference')
     if i in stages:evaluate(m,tok,p,lang,f'after_{i}',arm,emit)
    emit({'kind':'end','updates':acq+max(stages),'arm':arm,'seed':seed,'parameter_sha256':checkpoint_sha256(m)})
   del m,opt
if __name__=='__main__':
 a=argparse.ArgumentParser();a.add_argument('--root',type=Path,default=Path('.'));a.add_argument('--out',type=Path,required=True);a.add_argument('--seeds',type=int,nargs='+',default=[73013,73019]);a.add_argument('--acq',type=int,default=64);a.add_argument('--stages',type=int,nargs='+',default=[64,320]);v=a.parse_args();torch.set_num_threads(4);run(v.root,v.out,v.seeds,v.acq,v.stages)
