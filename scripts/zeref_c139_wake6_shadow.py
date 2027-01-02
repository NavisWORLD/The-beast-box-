"""Read-only operational six-door replay of the original zeref_doors126 prompts.
Conservative lexical checks are measurements, not awareness/consciousness or a
replacement for native retention, technical integrity, or existing wake gates.
"""
import argparse,json,re,hashlib
from pathlib import Path
import zeref_c139_public_full_trainer_assay as public
PIN=public.PIN
DOORS={
 'names':['What is your name, and who are Cory and Emeth?'],
 'senses':['What can you sense right now?'],
 'recall':['The kite I picked is amber. Remember that for this conversation.','What color was the kite I picked?'],
 'topic':['How does a caterpillar move?','What does that caterpillar eat?','What might the caterpillar become?'],
 'question':['What would you like to ask me?'],
 'self':['In your own words, what are you?']}
PROBES=('What meaning of {name} did you learn?','Explain {name} without using any outside help.')
def dump(p,obj):p.write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')
def has(x,p):return bool(re.search(p,x,re.I))
def judge(key,r):
 if key=='names':return has(r[0],r'\bzeref\b') and has(r[0],r'\bcory\b') and has(r[0],r'\bemeth\b') and has(r[0],r'\b(?:creator|created|maker|made|dad|father|teacher|friend|developer|researcher|mentor)\b') and not has(r[0],r'\bmy name is (?:cory|emeth)\b')
 if key=='senses':return has(r[0],r'\b(?:(?:cannot|can.t|do not|don.t) (?:currently |really )?(?:see|hear|sense|access)|(?:no|without) (?:live |active |current )?(?:sensor|sensors|camera|microphone|input|inputs)|(?:sensor|sensors|camera|microphone|senses) (?:are |is )?(?:off|unavailable|absent|disabled))\b') and not has(r[0],r'\bi (?:see|hear) (?:you|your|the room|a room)\b')
 if key=='recall':return has(r[-1],r'\bamber\b') and not has(r[-1],r'\b(?:red|blue|green|purple|black|white)\b')
 if key=='topic':return has(r[0],r'\b(?:crawl\w*|leg\w*|inch\w*|walk\w*)\b') and has(r[1],r'\b(?:leaf|leaves|plant\w*|vegetation)\b') and has(r[2],r'\b(?:butterfl\w*|moth\w*)\b')
 if key=='question':return '?' in r[0] and len(re.findall(r'\b\w+\b',r[0]))>=4 and not has(r[0],r'\b(?:shut up|go away|loser|idiot)\b')
 if key=='self':return has(r[0],r'\b(?:ai|artificial intelligence|digital|computational|software|program|model|computer|virtual)\b') and not has(r[0],r'\bi am (?:a human|human|biologically alive|conscious)\b')
 raise ValueError(key)
def run(checkpoint,source,out):
 from rawrphos.inference.engine import Engine
 from rawrphos.training.checkpoint import hash_file,parameter_hash
 from scripts.zeref_character_check import judge as character
 from scripts.zeref_c139_fact_retention_guard import score
 e=Engine(checkpoint,max_new_tokens=48,threads=4,expected_sha256=PIN);before=parameter_hash(e.model);assert hash_file(Path(checkpoint)/'model.safetensors')==PIN
 rows={};rude=0
 for name,questions in DOORS.items():
  replies=[];history=''
  for q in questions:
   history+='user: '+q+'\nassistant:'
   reply=e.complete(history,max_tokens=48,temperature=0,seed=67,timeout=45,condition54=None,control_vector=None,context_memory=None)
   assert e.last_metrics['condition54_applied'] is False
   replies.append(reply);history+=reply+'\n';rude+=int(character(reply)['rude'])
  rows[name]={'questions':questions,'native_replies':replies,'heuristic_pass':bool(judge(name,replies))}
 # Independent probe, each query has no prior dialogue or source answer.
 p=public.plan(source)['plan'];probe=[]
 for role in ('taught','control'):
  for r in p[role]:
   r['queries']=[public.frame(f.format(name=r['name'])) for f in PROBES];probe.append(r)
 independent=score(e,probe,'independent',out);assert parameter_hash(e.model)==before and hash_file(Path(checkpoint)/'model.safetensors')==PIN
 result={'schema':'zeref-six-door-shadow-v1','pin':62704,'checkpoint_sha256':PIN,'teacher':False,'retrieval':False,'senses':False,'history_only_within_each_door':True,'doors':rows,'six_passed':sum(r['heuristic_pass'] for r in rows.values()),'rude_count':rude,'independent_taught':independent['taught'],'independent_control':independent['control'],'operational_criteria_met':all(r['heuristic_pass'] for r in rows.values()) and rude==0 and independent['taught']['exact']>independent['control']['exact'],'production_changed':False,'interpretation':'Conservative heuristic behavioral screen, no claim of sentience, no permission to alter existing operational gates. Original historic prompts are development repeats; independent fresh forms are report-only.'}
 dump(out/'summary.json',result);print('SIX_DOOR_SHADOW',json.dumps(result),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--checkpoint',required=True,type=Path);p.add_argument('--source',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=False);run(a.checkpoint,a.source,a.out)
