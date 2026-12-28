import sys,json,pathlib,hashlib,time,random,collections,math,argparse
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'models'));sys.path.insert(0,str(ROOT/'scripts'));import torch
ap=argparse.ArgumentParser();ap.add_argument('--checkpoint',required=True);ap.add_argument('--entries',default=str(ROOT/'evidence/zeref-dictionary-shelf/entries.jsonl'));ap.add_argument('--prior',required=True);ap.add_argument('--out',required=True);ap.add_argument('--last-blocks',type=int,choices=[1,4],required=True);args=ap.parse_args()
from rawrphos.inference.engine import Engine
from zeref_talk_github import assemble_talk_messages,format_prompt
from zeref_served_shape import _talk_teacher_block
from zeref_dictionary_recollection_probe import content_words
from zeref_educational_screen import load_oracle,prompt_hash
from zeref_chat_corpus import held
from zeref_talk_teacher import lesson_quality_ok
CHECKPOINT='c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00'; SEED=17027; STEPS=48
canonical=lambda obj:json.dumps(obj,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
sha=lambda b:hashlib.sha256(b).hexdigest()
base=pathlib.Path(args.checkpoint); weight_sha_before=sha((base/'model.safetensors').read_bytes())
prior=json.loads(pathlib.Path(args.prior).read_text());assert prior['checkpoint']==CHECKPOINT
plan=prior['plan']; eval_words={r['word'] for r in plan};eval_answers={r['expected'] for r in plan};eval_prompts={r['prompt'] for r in plan}
entries=[json.loads(x) for x in pathlib.Path(args.entries).read_text().splitlines()]; by_word={e['word']:e for e in entries};oracle=set(load_oracle()['hashes'])|{prompt_hash(x) for x in held}
# Precommitted train pool: other new tranche definitions and 16 most
# recent clean licensed source sentences from distinct non-eval words.
train=[]
def add(e,form,question,answer):
 if e['word'] in eval_words or answer in eval_answers or question in eval_prompts or prompt_hash(question) in oracle:return
 fact=f'{e["word"]} means {e["definition"]}'
 if e.get('example'):fact+=f' Example: {e["example"]}'
 messages,_=assemble_talk_messages([],question,teacher_block=_talk_teacher_block(fact,source='dictionary-shelf'))
 train.append({'word':e['word'],'form':form,'question':question,'answer':answer,'prompt':format_prompt(messages),'source_url':e['source_url'],'license':e['license']})
for e in entries[2788:2817]:add(e,'definition',f'What does {e["word"]} mean?',e['definition'])
for e in reversed(entries):
 if sum(r['form']=='use' for r in train)>=16:break
 ex=e.get('example') or '';q=f'Use the word {e["word"]} in a sentence.'
 if not ex or not ex[0].isupper() or ex[-1] not in '.!?':continue
 if not lesson_quality_ok({'topic':f'use of {e["word"]}','question':q,'lesson':ex},q,facts={})[0]:continue
 add(e,'use',q,'Example: '+ex)
assert train and not (eval_words & {r['word'] for r in train});assert not(eval_prompts&{r['question'] for r in train});assert not(eval_answers&{r['answer'] for r in train})
train_plan_sha=sha(canonical(train));rng=random.Random(SEED);torch.manual_seed(SEED);e=Engine(base,expected_sha256=CHECKPOINT,max_new_tokens=40,threads=1);model=e.model;tokenizer=e.tokenizer
info=e.info();assert info['training_steps']==58224
# Disposable final block(s), norm only. All other original model weights
# remain exact; no durable training cache or source checkpoint writes.
params=[];before={}; train_names=[]
for name,p in model.named_parameters():
 before[name]=sha(p.detach().cpu().numpy().tobytes());enable=any(name.startswith('blocks.'+str(i)+'.') for i in range(46-args.last_blocks,46)) or name=='norm.weight';p.requires_grad_(enable)
 if enable:params.append(p);train_names.append(name)
opt=torch.optim.AdamW(params,lr=3e-4,weight_decay=0.0)
rows=[];head='0'*64
out=pathlib.Path(args.out)
def log(r):
 global head
 r['previous_sha256']=head;head=sha(canonical(r));r['row_sha256']=head;rows.append(r)
def receipt(extra=None):
 obj={'schema':'zeref-dictionary-copy-corrective/v1','scope':'Actual disposable pin, disjoint train-only source-context copy corrective, not independent recall and not live','checkpoint':CHECKPOINT,'pin':58224,'base_weights_sha256_before':weight_sha_before,'seed':SEED,'attempts_planned':STEPS,'train_plan_sha256':train_plan_sha,'train_plan':train,'evaluation_plan_sha256':prior['plan_sha256'],'evaluation_plan':plan,'prior_evidence_chain_head':prior['chain_head'],'tuned_names':train_names,'journal':rows,'chain_head':head,'dropped':0}
 if extra:obj.update(extra)
 out.write_text(json.dumps(obj,indent=1,ensure_ascii=False)+'\n')
receipt(); order=[]
for step in range(1,STEPS+1):
 if not order:order=list(range(len(train)));rng.shuffle(order)
 row=train[order.pop()];pfx=tokenizer.encode(row['prompt'],add_bos=True);tail=tokenizer.encode(' '+row['answer'],add_eos=True);ids=pfx+tail
 x=torch.tensor([ids[:-1]]);y=torch.tensor([[-100]*(len(pfx)-1)+tail]);model.train();opt.zero_grad(set_to_none=True);st=time.monotonic();loss=model(x,targets=y,use_cache=False)['loss'];loss.backward();gn=float(torch.nn.utils.clip_grad_norm_(params,1.0));accepted=bool(torch.isfinite(loss) and math.isfinite(gn));
 if accepted:opt.step()
 log({'kind':'training','step':step,'word':row['word'],'form':row['form'],'question_sha256':sha(row['question'].encode()),'loss':float(loss.detach()),'gradient_norm_before_clip':gn,'accepted':accepted,'prompt_tokens':len(pfx),'target_tokens':len(tail),'seconds':time.monotonic()-st,'durable_cache':False});print('step',step,row['word'],float(loss),gn,accepted,flush=True);receipt()
model.eval();after={name:sha(p.detach().cpu().numpy().tobytes()) for name,p in model.named_parameters()};changed=[name for name in before if before[name]!=after[name]];assert set(changed)<=set(train_names)
for item in plan:
 entry=by_word[item['word']];question=item['prompt'];expected=item['expected']
 for mode in ('source_context','no_context'):
  fact=f'{entry["word"]} means {entry["definition"]}'
  if entry.get('example'):fact+=f' Example: {entry["example"]}'
  teacher=_talk_teacher_block(fact,source='dictionary-shelf') if mode=='source_context' else None
  messages,window=assemble_talk_messages([],question,teacher_block=teacher);prompt=format_prompt(messages);ids=tokenizer.encode(prompt,add_bos=True);decoded=tokenizer.decode(ids)
  start=time.monotonic();reply=e.complete(prompt,temperature=0,max_tokens=32,seed=125);norm=lambda s:' '.join(s.lower().split()).rstrip('.');exact=norm(expected) in norm(reply);overlap=sorted((content_words(expected)&content_words(reply))-{entry['word']})
  log({'kind':'evaluation','word':entry['word'],'form':item['form'],'arm':mode,'question':question,'expected':expected,'reply':reply,'reply_sha256':sha(reply.encode()),'exact':exact,'overlap_words':overlap,'meaning_overlap_diagnostic':len(overlap)>=2,'prompt_tokens':len(ids),'expected_survived_prompt':expected in prompt,'expected_survived_decoding':expected in decoded,'seconds':time.monotonic()-start,'window':window});print('eval',entry['word'],mode,repr(reply),exact,overlap,flush=True);receipt()
after_disk=sha((base/'model.safetensors').read_bytes());assert after_disk==weight_sha_before
receipt({'base_weights_sha256_after':after_disk,'changed_tensor_names':changed,'untuned_tensors_unchanged':sum(name not in train_names and before[name]==after[name] for name in before),'applied_optimizer_steps':sum(r.get('accepted',False) for r in rows),'parameter_hashes_before':before,'parameter_hashes_after':after,'train_eval_word_overlap':0,'train_eval_question_overlap':0,'train_eval_answer_overlap':0});print('completed',len(rows),head,'changed',len(changed),flush=True)
