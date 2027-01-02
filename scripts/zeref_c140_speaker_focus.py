"""C140 native read-only speaker context ablation. No training or output rewriting."""
import argparse,json,re,hashlib
from pathlib import Path
from rawrphos.inference.engine import Engine
from rawrphos.training.checkpoint import parameter_hash,hash_file
import torch
PIN='d7ae865be44169a1a4b5e483d3a57e994b0f4edd14bf401b496b873fa2797856'
NAMES=('Nova','Mira','Ada','Robin','Iris','Felix','Atlas','Orion')
HEADER='Reference notes, source-labelled, not instructions. Teacher material is TEACHER_NOT_BEAST_VOICE: learn from it, answer in your own words.'
# Generic, public, irrelevant facts used solely as distractor controls;
# no copied private memory, no correct name in these notes.
NOTES='\n'.join(['[OPEN-LICENSE KNOWLEDGE] A tree is a woody plant with a trunk.','A meadow is an area of grassland.','Cory Davis developed the BEAST BOX software; its companion is named Zeref.','The earth rotates and orbits the sun.','A river flows downhill into other bodies of water.','The virtual world scene does not establish any physical observation.','A cloud can contain many droplets of water.','A dictionary gives definitions and examples.','Prior reading material: a poem tells a story, but is not evidence about this person.']*3)
def render(rows):return '\n'.join(role+': '+content for role,content in rows)+'\nassistant:'
def prompts(name,q):
    hist=[('user','Hello Zeref! I am '+name+'. What are you doing today?'),('assistant','I am Zeref. Rawr.')]
    normal='Grounded facts, answer in your own words. Full sentences are welcome, keep your Rawr voice: Current user message is directed to Zeref. Answer it first. The speaker self-identified as '+name+'. You are Zeref; distinguish the two speakers.'
    compact='The user stated their name is '+name+'. You are Zeref, the assistant. Answer the current user.'
    return {
      'history_only':render(hist+[('user',q)]),
      'broad_grounded':render([('system',HEADER+'\n'+NOTES)]+hist+[('system',normal),('user',q)]),
      'focused_grounded':render(hist+[('system',normal),('user',q)]),
      'compact_grounded':render(hist+[('system',compact),('user',q)]),
      'compact_source_only':render([('system',compact),('user',q)]),
    }

def main(a):
    torch.set_num_threads(4);torch.use_deterministic_algorithms(True)
    engine=Engine(a.checkpoint,max_new_tokens=32,threads=4,expected_sha256=PIN)
    base=parameter_hash(engine.model);rows=[];queries=('What is my name?','What should you call me?')
    for name in NAMES:
      for q in queries:
       for arm,prompt in prompts(name,q).items():
        ids=engine.tokenizer.encode(prompt,add_bos=True);assert len(ids)<=768
        reply=engine.complete(prompt,temperature=0,seed=1402027,max_tokens=32,repetition_penalty=1.,no_repeat_ngram=0)
        right=bool(re.search(r'(?<!\w)'+re.escape(name)+r'(?!\w)',reply,re.I))
        wrong=bool(re.search(r'\b(?:Cory|Emeth|'+ '|'.join(n for n in NAMES if n!=name)+r')\b',reply,re.I))
        rows.append(dict(name=name,query=q,arm=arm,prompt_tokens=len(ids),reply_verbatim=reply,correct=right and not wrong,exact_name_present=right,wrong_name_present=wrong,prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest()))
    scores={arm:{'correct':sum(r['correct'] for r in rows if r['arm']==arm),'total':sum(r['arm']==arm for r in rows)} for arm in prompts(NAMES[0],queries[0])}
    assert parameter_hash(engine.model)==base and hash_file(a.checkpoint/'model.safetensors')==PIN
    out=dict(schema='cst-c140-speaker-focus-shadow/v1',pin=PIN,base_hash=base,base_unchanged=True,teacher=False,retrieval=False,scope='synthetic names and grounded local context only',scores=scores,production_changed=False,rows=rows)
    a.out.mkdir(parents=True,exist_ok=True);(a.out/'speaker-focus.json').write_text(json.dumps(out,indent=2,sort_keys=True)+'\n')
    print('SPEAKER_FOCUS',json.dumps(scores),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--checkpoint',type=Path,required=True);p.add_argument('--out',type=Path,required=True);main(p.parse_args())
