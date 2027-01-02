"""Full 006 parameter/AdamW/kept-prefix assay on PUBLIC approved source + real archived game rows.
Never invokes canonical main, opens production recovery, or uploads experimental weights.
The ordinary confidential production mix and recorded archive synapse are deliberately absent.
"""
import argparse, hashlib, json, os, random, shutil
from pathlib import Path
PIN='ceba4735766d5fdca48dbb7101e44b0c66d5b8f6138886ee2484bffbc7250640'
SOURCE_COMMIT='23d80b3ac29d91cb7425bf86145884d781f4a9e3'
SOURCE_SHA='7d83c74b009d75f0c4f913fd0aeade7540ea3cc6b689633f4fd275eefc017964'
GAME_SHA='5cfe00fa29dc06de57a04b4f53f737e004f335b7e726fddf760decc46c243044'
GAME_MAN_SHA='641053116f327d6355e1f143e1dfaeb542095f090fa156e78d4c7cd379b20a12'
SEED=8390139
SUPPORT=('Explain the term {name} in a brief factual answer.','Teach a newcomer about {name}.','Before changing subjects, give a clear definition of {name}.')
PROBE=('Could you state what {name} refers to in one sentence?','A student asks about {name}. What meaning should they learn?')
ITEMS={
 'taught':[
 ('caterpillar','14189032564fa11bdefefa47386e51657bf2148d8850358359896feca60f3a61',('larva','butterfly')),
 ('passenger','1fecd42e7cfceb0ee518d38154cb78bdb906f293da421ca8f207614139faceef',('person','travel')),
 ('cosmos','2dc0d689b7b42ec57bec99e32aa640d56e8b922b7ea66fdceb5a587c8c8fb33f',('universe','system'))],
 'wash':[
 ('zoo','dee17c06ddce1f87441dfa0213fed19262d63a42513f0d8316f31cf3d764ceae',('park','animal')),
 ('plum','80064b3eff41db9a0e3753347f77e661779fb76164d154c7a7da923487e69e7f',('fruit','purple')),
 ('scaly','81a469e02aaebccb988eec640d6d90240de0ac124020b597cb2b1fed7cbd01f1',('covered','scales')),
 ('happen','bce41a3e7771327f0a7482c61051147a9124cc9f43b560ff7ba59722c250a046',('occur','take place')),
 ('dried','7d879cc7eba334f907c531e96955faefdc3da0ab6768496907adb133675632d8',('water','moisture')),
 ('first','900294ef19349ddf7e4635c35bc98f529a7b9458a57b25d3d8947e4da3438c6f',('preced','other')),
 ('butterfly','99df4e79ef9ef61add8bb40bc3e1b75df63465fa0a871700496c0efea40562ca',('insect','lepidoptera')),
 ('after','f5d11c8e69325ca2f391ffa2f65631dbc2a2b78de295d8a244e5c969de019b52',('behind','time'))],
 'control':[
 ('academy','680a20e0d56fcd21d2b9aa7490199d8ad0ca8bf3c50c791d38cfbdba1f67e8de',('institution','education')),
 ('planetary','47093e9dd22250f946b711272b3d009e3acf8a37ab7dc8506f095f567037e0a5',('planet','sun')),
 ('spain','6fb3f992dd140cc3c06fb3885035ca68a1c6cb2765765276e548ed6fed6f323d',('country','europe'))]}
def digest(b):return hashlib.sha256(b).hexdigest()
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,sort_keys=True,indent=2,allow_nan=False)+'\n')
def norm(s):return ' '.join(''.join(c if c.isalnum() or c.isspace() else ' ' for c in s.lower()).split())
def frame(q):return 'user: '+q+'\nassistant:'
def plan(source):
 raw=source.read_bytes();assert digest(raw)==SOURCE_SHA
 by={digest(l):json.loads(l) for l in raw.splitlines() if l.strip()}
 result={}
 for role,spec in ITEMS.items():
  rows=[]
  for name,h,words in spec:
   src=by[h];assert src['source']=='zeref-self-study-taught' and src['label']=='TAUGHT'
   support=[src['user']]+[t.format(name=name) for t in SUPPORT] if role!='control' else []
   rows.append(dict(name=name,role=role,source_row_sha256=h,source_commit=SOURCE_COMMIT,license=src['license'],origin=src['origin'],answer=' '+src['assistant'].strip(),keywords=list(words),support=[frame(q) for q in support],queries=[frame(q.format(name=name)) for q in PROBE]))
  result[role]=rows
 supports={norm(q) for rows in result.values() for r in rows for q in r['support']};queries={norm(q) for rows in result.values() for r in rows for q in r['queries']};assert not supports&queries
 return {'schema':'zeref-public-full-trainer-assay/v1','pin':PIN,'source_sha256':SOURCE_SHA,'game_sha256':GAME_SHA,'game_manifest_sha256':GAME_MAN_SHA,'seed':SEED,'attempts_per_phase':320,'recipe_index':2,'chat_per_batch':15,'game_per_batch':1,'replayed_observations':True,'teacher_off_at_score':True,'retrieval_off_at_score':True,'spark_archive_absent':True,'production_routed':False,'success_rule':'terminal and kept compared separately; preserve >=80% of newly acquired old prompt intersection and >=80% of newly acquired unprotected new prompt intersection, both nonzero; no additional exact control vs baseline; no semantic gate bypass','plan':result}
def train(a,locked):
 import torch
 from scripts import zeref_continuation_006 as tr
 from scripts.zeref_educational_screen import verify_mix_rows,prompt_hash
 from scripts.zeref_self_study_training import validate_self_study_row
 from scripts.zeref_served_shape import encode_chat_row
 from scripts.zeref_lesson_dose import link,bind_recall_variants
 from rawrphos.training.checkpoint import load_checkpoint,save_checkpoint,parameter_hash,hash_file,rng_state
 from rawrphos.inference.engine import Engine
 from scripts.zeref_c139_fact_retention_guard import score
 from scripts.rawrphos_chat_eval import PAIRS
 from scripts.zeref_heldout_b import PAIRS_B
 assert os.environ.get('ZEREF_006_PUBLIC_RETENTION_ASSAY')=='1'
 assert tr.BATCH==16 and tr.UPDATES==320 and tr.LR==.00005 and tr.GEAR_LR_MULT==10 and tr.LENGTH_GROUPING and tr.LOSS_WEIGHTING=='row'
 assert not tr.STEP_SIGNAL and not tr.TICK_SYNAPSE and not tr.GROW_LAYERS and not tr.GROW_WIDTH and not tr.GROW_VOCAB and not tr.GROW_BODY
 assert hash_file(a.checkpoint/'model.safetensors')==PIN
 torch.set_num_threads(tr.training_threads());torch.use_deterministic_algorithms(True)
 torch.manual_seed(SEED);random.seed(SEED)
 source={digest(l):json.loads(l) for l in a.source.read_bytes().splitlines() if l.strip()}
 rows=locked['plan'];texts=[]
 for v in rows.values():
  for r in v:
   src=source[r['source_row_sha256']];assert validate_self_study_row(src)
   for f in r['support']:
    texts.append(dict(src,user=f.removeprefix('user: ').removesuffix('\nassistant:')))
 # Full existing educational screen (oracle plus all current gate prompts).
 verify_mix_rows(texts)
 game,game_sha,frames=tr.inspect_source();assert game_sha==GAME_SHA and hash_file(tr.IN/'native-evidence-manifest.json')==GAME_MAN_SHA
 train_frames=[r for r in frames if r['episode']<3];hold_frames=[r for r in frames if r['episode']==3];assert len(train_frames)==42 and len(hold_frames)==14
 parent=load_checkpoint(a.checkpoint,expected_checkpoint_sha256=PIN,load_training_state=True);tok=parent['tokenizer'];orig_hash=parameter_hash(parent['model'])
 pool=[(r['action'],tr.tokens(tok,tr.prompt(r),'ACTION: '+r['action'])) for r in train_frames]
 game_hold=[tr.tokens(tok,tr.prompt(r),'ACTION: '+r['action']) for r in hold_frames]
 def chat_pairs(pairs):return [tr.tokens(tok,f'user: {q}\nassistant:', ' '+a) for q,a in pairs]
 chat_a=chat_pairs(PAIRS);chat_b=chat_pairs(PAIRS_B);general_ret=[tr.tokens(tok,'User: Say hello.\nAssistant: ','Hello.'),tr.tokens(tok,'User: What is two plus two?\nAssistant: ','Four.')]
 pin_a=tr.pair_nll(parent['model'],chat_a);pin_ret=tr.nll(parent['model'],general_ret);pin_b=tr.pair_nll(parent['model'],chat_b);bar_a=max(.01,pin_a)*1.005;bar_ret=max(.01,pin_ret*1.10)
 del parent
 engine=Engine(a.checkpoint,max_new_tokens=24,threads=tr.training_threads(),expected_sha256=PIN)
 def evaluate(model,stage,attempted,applied):
  before=parameter_hash(model);old=engine.model;engine.model=model;model.eval()
  try: native=score(engine,rows['taught']+rows['wash']+rows['control'],stage,a.out)
  finally:engine.model=old
  record={'stage':stage,'attempted':attempted,'applied':applied,'parameter_sha256':before,'native':native,'general_chat_a_nll':tr.pair_nll(model,chat_a),'general_chat_b_nll':tr.pair_nll(model,chat_b),'general_retention_nll':tr.nll(model,general_ret),'game_heldout_nll':tr.nll(model,game_hold)}
  assert parameter_hash(model)==before;dump(a.out/(stage+'-measurement.json'),record);print('PUBLIC_FULL_ASSAY_MEASURE',json.dumps(record),flush=True);return record
 baseline=evaluate(engine.model,'baseline',0,0)
 def pool_rows(role):
  out=[]
  for r in rows[role]:
   src=source[r['source_row_sha256']]
   for frame_ in r['support']:
    user=frame_.removeprefix('user: ').removesuffix('\nassistant:');derived=dict(src,user=user)
    item=encode_chat_row(tok.encode,derived);assert item is not None and not item.get('served_shape')
    link(derived,item,r['source_row_sha256']);item['lesson_id']=digest((r['source_row_sha256']+':'+prompt_hash(user)).encode());out.append(item)
  return out
 old=pool_rows('taught');new=pool_rows('wash')
 # Existing matched source variants are bound to original exact row identity.
 replay=[];occupied={prompt_hash(x['user']) for x in texts if x['user'] not in [f.removeprefix('user: ').removesuffix('\nassistant:') for row in rows['taught'] for f in row['support'][1:]]}
 for r in rows['taught']:
  src=source[r['source_row_sha256']];entry=encode_chat_row(tok.encode,src);link(src,entry,r['source_row_sha256']);assert bind_recall_variants(src,entry,tok.encode,occupied);assert len(entry['recall_variants'])==3;replay.append(entry)
 mult,floor,anchor,chat_pb,pre_pb,eval_every,fresh,ema,tolerance,_=tr.CAND_SPECS[2];assert chat_pb==15 and pre_pb==0
 def selection(m):return tr.selection_score(tr.pair_nll(m,chat_a),tr.nll(m,general_ret),bar_ret)
 def phase(parent_path,chat_rows,tag,seed,extra=()):
  measures={}
  def cb(m,which,attempted,applied):measures[which]=evaluate(m,tag+'-'+which,attempted,applied)
  torch.manual_seed(seed);random.seed(seed)
  m,o,g,logs=tr.train_variant(parent_path,tok,pool,seed,chat_rows,selection,lr=tr.LR*mult,min_frac=floor,anchor_mult=anchor,chat_per_batch=chat_pb,pretrain_per_batch=pre_pb,eval_every=eval_every,fresh_weight=fresh,ema_decay=ema,dose_tolerance=tolerance,selection_chat_a_bar=bar_a,public_assay_replay=extra,public_assay_measure=cb)
  dump(a.out/(tag+'-trainer-receipts.json'),logs);return m,o,g,measures
 acquired,opt,g,acq=phase(a.checkpoint,old,'acquisition',SEED)
 immediate=acq['kept'];summary={'schema':'zeref-public-full-trainer-assay/v1','pin':PIN,'production_changed':False,'recipe':tr.recipe_receipt(tr.CAND_SPECS[2]),'normal_batch':16,'parent_parameter_sha256':orig_hash,'archive_synapse_enabled':False,'public_only':True,'native_game_replayed':True,'baseline':baseline,'acquisition':acq}
 dump(a.out/'summary.json',summary)
 def hits(stage,role):
  return {r['prompt'] for r in json.loads((a.out/(stage+'-native.json')).read_text()) if r['role']==role and r['exact'] and r['form'].startswith('heldout')}
 acquired_old=hits('acquisition-kept','taught')-hits('baseline','taught')
 if not acquired_old:
  summary['result']='No new exact old-query acquisition in the normal kept prefix; retention comparison cannot honestly be claimed.' 
 else:
  scratch=a.scratch/'acquired';base_meta=json.loads((a.checkpoint/'metadata.json').read_text());names={id(p):n for n,p in acquired.named_parameters()};base_meta.update({'training_steps':base_meta['training_steps']+immediate['applied'],'optimizer_group_param_names':[[names[id(p)] for p in group['params']] for group in opt.param_groups],'scope':'PUBLIC_ASSAY_NOT_APPROVED_NOT_PROMOTABLE'})
  save_checkpoint(scratch,acquired,tok,base_meta,{'optimizer':opt.state_dict(),'rng':getattr(opt,'zeref_kept_rng',rng_state()),'data_rng':g.get_state()})
  del acquired,opt,g
  for tag,extra in [('wash_only',()),('matched_replay',replay)]:
   m,o,g,rr=phase(scratch,new,tag,SEED+1,extra);summary[tag]=rr;del m,o,g;dump(a.out/'summary.json',summary)
  summary['criteria']={}
  import math
  for kind in ('terminal_raw','kept'):
   newly_wash=hits('wash_only-'+kind,'wash')-hits('baseline','wash')
   old_retained=hits('matched_replay-'+kind,'taught')&acquired_old
   new_retained=hits('matched_replay-'+kind,'wash')&newly_wash
   extra_controls=hits('matched_replay-'+kind,'control')-hits('baseline','control')
   summary['criteria'][kind]={'acquired_old':len(acquired_old),'old_retained':len(old_retained),'wash_newly_acquired':len(newly_wash),'newly_acquired_intersection':len(new_retained),'new_control_exact':len(extra_controls),'met':bool(acquired_old and newly_wash and len(old_retained)>=math.ceil(.8*len(acquired_old)) and len(new_retained)>=math.ceil(.8*len(newly_wash)) and not extra_controls)}
  shutil.rmtree(scratch)
 summary['disk_hash_unchanged']=hash_file(a.checkpoint/'model.safetensors')==PIN;assert summary['disk_hash_unchanged'];dump(a.out/'summary.json',summary);print('PUBLIC_FULL_ASSAY_FINAL',json.dumps(summary),flush=True)
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--locked',type=Path,required=True);p.add_argument('--write-plan',action='store_true');p.add_argument('--checkpoint',type=Path);p.add_argument('--out',type=Path);p.add_argument('--scratch',type=Path);a=p.parse_args();locked=plan(a.source)
 if a.write_plan:dump(a.locked,locked)
 else:
  assert locked==json.loads(a.locked.read_text());a.out.mkdir(parents=True,exist_ok=False);a.scratch.mkdir(parents=True,exist_ok=True);train(a,locked)
