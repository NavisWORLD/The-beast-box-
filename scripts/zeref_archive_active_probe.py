"""Reproduce the four-update disposable archive native-tick test.

Run from repository root. All paths are explicitly supplied, no network or production writes.
"""
import argparse,ast,hashlib,json,pathlib,torch,time
from tokenizers import Tokenizer
from safetensors.torch import load_file,save_file
from rawrphos.architecture.model import RawrphosLM,RawrphosConfig,tick_synapse_checkpoint_receipt
from scripts.zeref_archive_synapse import ArchiveSynapse,accumulate
from scripts.zeref_educational_screen import screen_mix_rows,verify_mix_rows
from scripts.zeref_served_shape import encode_chat_row
P=pathlib.Path
parser=argparse.ArgumentParser(description='Disposable real-checkpoint active archive path receipt; never promotes')
for name in ('table','checkpoint','corpus','cond-meta','out'):
 parser.add_argument('--'+name,type=P,required=True)
parser.add_argument('--expected-checkpoint',required=True)
parser.add_argument('--expected-cond-meta-sha256',required=True)
parser.add_argument('--parent-step',type=int,required=True)
args=parser.parse_args()
args.out.mkdir(parents=True,exist_ok=False)
def lit(file,name):
 for a in ast.parse(P(file).read_text()).body:
  if isinstance(a,ast.Assign) and any(isinstance(t,ast.Name) and t.id==name for t in a.targets):
   return ast.literal_eval(a.value)
 raise ValueError(name)
gate=json.load(open('scripts/zeref_gate_sets_v2.json'))
held=[p for p,_ in lit('scripts/rawrphos_chat_eval.py','PAIRS')+lit('scripts/zeref_heldout_b.py','PAIRS_B')]
held+=lit('scripts/rawrphos_chat_eval.py','CHAT')+lit('scripts/zeref_character_check.py','CHARACTER_PROMPTS')
held += [r['user'] for k in ('set_a_added','set_b_added','chat_added') for r in gate[k]]
held={p.strip().lower() for p in held}
rows=[]
for line in args.corpus.read_text().splitlines():
 r=json.loads(line);pr=r.get('provenance') or {}
 if r.get('mode')=='chat' and r.get('label')=='TAUGHT' and r.get('license')=='CC-BY-SA-4.0' and pr.get('label')=='TEACHER_NOT_BEAST_VOICE' and pr.get('teacher_review_passed') is True and pr.get('source_lane')=='zeref-dictionary-shelf' and pr.get('dictionary_license')=='CC-BY-SA-4.0' and str(pr.get('dictionary_source_url','')).startswith('https://en.wiktionary.org/wiki/'):
  rows.append(r)
kept,screen=screen_mix_rows(rows,gate_prompts=held)
assert screen['gate_hash_count']==262 and screen['gate_sha256']=='160f3fb71413df5056a8f3fc1f226f2884673d129cfd9cc01957fd05398af9c6'
confirmed=verify_mix_rows(kept,gate_prompts=held);assert confirmed['excluded_rows']==confirmed['invalid_rows']==0
tok=Tokenizer.from_file(str(args.checkpoint/'tokenizer/tokenizer.json'))
def encode(s,add_bos=False,add_eos=False):
 return ([1] if add_bos else [])+tok.encode(s,add_special_tokens=False).ids+([2] if add_eos else [])
examples=[]
for r in kept:
 e=encode_chat_row(encode,r)
 if e is not None:
  examples.append((e,hashlib.sha256(json.dumps(r,sort_keys=True).encode()).hexdigest()))
assert len(examples)>=32
torch.set_num_threads(4);torch.manual_seed(241)
src=args.checkpoint/'model.safetensors';sha=hashlib.sha256(src.read_bytes()).hexdigest()
assert sha==args.expected_checkpoint
model=RawrphosLM(RawrphosConfig.from_dict(json.loads((args.checkpoint/'config.json').read_text())))
model.load_state_dict(load_file(str(src)),strict=True);model.eval();model.requires_grad_(False);model.norm.requires_grad_(True)
opt=torch.optim.AdamW(model.norm.parameters(),lr=1e-4,weight_decay=0.0)
base=model.cond_in.weight.detach().clone()
cond_raw=args.cond_meta.read_bytes();assert hashlib.sha256(cond_raw).hexdigest()==args.expected_cond_meta_sha256
o=json.loads(cond_raw);cond=torch.tensor(o['cond62']['vector62'],dtype=torch.float32).repeat(8,1)
arc=ArchiveSynapse(args.table,args.parent_step);summary={};state={};events=[]
t=time.perf_counter()
for n in range(4):
 batch=examples[n*8:(n+1)*8];L=max(len(e['input']) for e,_ in batch)
 x=torch.tensor([e['input']+[0]*(L-len(e['input'])) for e,_ in batch]);y=torch.tensor([e['target']+[-100]*(L-len(e['target'])) for e,_ in batch]);mask=torch.tensor([[True]*len(e['input'])+[False]*(L-len(e['input'])) for e,_ in batch])
 opt.zero_grad(set_to_none=True)
 loss=model(x,targets=y,attention_mask=mask,condition54=cond)['loss'];assert torch.isfinite(loss);loss.backward()
 grad=float(torch.nn.utils.clip_grad_norm_(model.norm.parameters(),1.,error_if_nonfinite=True));opt.step()
 with torch.no_grad():post=model.token(x).detach().mean(1)
 native,r=arc.apply(model,cond[:,18:54],cond[:,54:62],post,accepted_step=n+1,trace_state=state,dropped=[False]*8,protected_rows=[False]*8)
 accumulate(summary,r);events.append(dict(r,training_loss=float(loss.detach()),gradient_norm=grad,training_rows_sha256=[h for _,h in batch],target_tokens=int((y!=-100).sum())))
 print('step',n+1,'loss',float(loss.detach()),'actual_archive_slots',r['actual_archive_slot_delta'],'archive marginal zero',r['archive_marginal_vs_zero'],'shuffled',r['archive_marginal_vs_shuffled'],flush=True)
ck=tick_synapse_checkpoint_receipt(model,base)
save_file({'cond_in.weight':model.cond_in.weight.detach().contiguous()},str(args.out/'diagnostic-cond-in.safetensors'))
with torch.no_grad():model.cond_in.weight.copy_(base);model.cond_in.weight.copy_(load_file(str(args.out/'diagnostic-cond-in.safetensors'))['cond_in.weight'])
reload=tick_synapse_checkpoint_receipt(model,expected_sha256=ck['weights_sha256'])
assert hashlib.sha256(src.read_bytes()).hexdigest()==sha
receipt=dict(schema='zeref-archive-active-path-disposable-check/v1',source_checkpoint_sha256=sha,source_unchanged=True,architecture_layers=46,optimizer_parameters='norm_only',optimizer_steps=4,training_rows=32,corpus_sha256=hashlib.sha256(args.corpus.read_bytes()).hexdigest(),heldout_screen=confirmed,table_sha256=summary['table_sha256'],fixed_historical_cond62_tick=o['tick'],condition_meta_sha256=args.expected_cond_meta_sha256,condition_label='historical snapshot, not fresh device signal',summary=summary,events=events,checkpoint=ck,reload=reload,seconds=time.perf_counter()-t,promotable=False,live=False)
(args.out/'actual-archive-receipt.json').write_text(json.dumps(receipt,sort_keys=True,indent=2,allow_nan=False)+'\n')
print('RESULT',json.dumps({k:summary[k] for k in ('attempted','applied','absent','processed_bits','unique_processed_bits','marginal_vs_zero_path','marginal_vs_shuffled_path','actual_archive_slot_delta_path')},sort_keys=True),'restored',reload['hash_verified'],'seconds',receipt['seconds'],flush=True)
