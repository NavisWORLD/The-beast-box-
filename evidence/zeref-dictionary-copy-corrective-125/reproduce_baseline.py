import sys,json,pathlib,hashlib,time,argparse
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'models'));sys.path.insert(0,str(ROOT/'scripts'))
ap=argparse.ArgumentParser();ap.add_argument('--checkpoint',required=True);ap.add_argument('--entries',default=str(ROOT/'evidence/zeref-dictionary-shelf/entries.jsonl'));ap.add_argument('--out',required=True);args=ap.parse_args()
from rawrphos.inference.engine import Engine
from zeref_talk_github import assemble_talk_messages,format_prompt
from zeref_served_shape import _talk_teacher_block
from zeref_dictionary_recollection_probe import content_words
from zeref_educational_screen import load_oracle,prompt_hash
from zeref_chat_corpus import held
entries=[json.loads(x) for x in pathlib.Path(args.entries).read_text().splitlines()][2788:2817]
# Predeclared deterministic selection: first four definitions and first
# four full source sentences in append order, eligible disjoint prompts.
q=[]
for entry in entries[:4]:q.append((entry,'definition',f'Explain the meaning of the word {entry["word"]} in plain language.',entry['definition']))
examples=[e for e in entries if e.get('example') and e['example'][0].isupper() and e['example'][-1] in '.!?'][:4]
for entry in examples:q.append((entry,'use',f'Show me an example of how {entry["word"]} can be used.',entry['example']))
oracle=load_oracle()['hashes'];gate={prompt_hash(x) for x in held};assert not any(prompt_hash(x[2]) in oracle|gate for x in q)
ckpt=pathlib.Path(args.checkpoint);sha='c768adcca28504f6e33e615c41fb3a96c4e5e3a13c92bd2900fd662dd02bfb00';engine=Engine(ckpt,expected_sha256=sha,max_new_tokens=40,threads=1);info=engine.info();assert info['checkpoint_sha256']==sha and info['training_steps']==58224
rows=[]; plan=[{'word':e['word'],'form':form,'prompt':prompt,'expected':expected,'source_url':e['source_url'],'license':e['license']}for e,form,prompt,expected in q];plan_sha=hashlib.sha256(json.dumps(plan,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest();head='0'*64
out=pathlib.Path(args.out)
for e,form,question,expected in q:
 for mode in ('source_context','no_context'):
  fact=f'{e["word"]} means {e["definition"]}'
  if e.get('example'):fact+=f' Example: {e["example"]}'
  teacher=_talk_teacher_block(fact,source='dictionary-shelf') if mode=='source_context' else None
  messages,window=assemble_talk_messages([],question,teacher_block=teacher)
  prompt=format_prompt(messages);ids=engine.tokenizer.encode(prompt,add_bos=True); decoded=engine.tokenizer.decode(ids); assert len(ids)+32<=info['context_limit']
  start=time.monotonic();reply=engine.complete(prompt,temperature=0,max_tokens=32,seed=125)
  norm=lambda t:' '.join(t.lower().split()).rstrip('.')
  exact=norm(expected) in norm(reply);overlap=sorted((content_words(expected)&content_words(reply))-{e['word']});r={'word':e['word'],'form':form,'arm':mode,'question':question,'expected':expected,'reply':reply,'reply_sha256':hashlib.sha256(reply.encode()).hexdigest(),'exact':exact,'overlap_words':overlap,'meaning_overlap_diagnostic':len(overlap)>=2,'prompt_tokens':len(ids),'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest(),'expected_survived_prompt':expected in prompt,'expected_survived_decoding':expected in decoded,'window':window,'seconds':time.monotonic()-start,'source_url':e['source_url'],'license':e['license'],'source_context_label':'TAUGHT reference only' if mode=='source_context' else None,'live_teacher':False,'senses':False,'history':False,'previous_sha256':head};head=hashlib.sha256(json.dumps(r,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest();r['row_sha256']=head;rows.append(r);print(e['word'],form,mode,repr(reply),exact,overlap,flush=True)
  out.write_text(json.dumps({'schema':'zeref-dictionary-context-probe/v1','scope':'Actual disposable native pin, source context copy not independent recollection, no training','checkpoint':sha,'pin':58224,'plan_sha256':plan_sha,'plan':plan,'rows':rows,'chain_head':head,'dropped':0},indent=1,ensure_ascii=False)+'\n')
print('complete',len(rows),head)
