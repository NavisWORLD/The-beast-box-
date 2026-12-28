"""Independent chain, score, split and matched-dose audit; no model load."""
import json, hashlib, collections, statistics, pathlib, re
ROOT=pathlib.Path(__file__).resolve().parent
canonical=lambda x:json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
sha=lambda b:hashlib.sha256(b).hexdigest()
normalize=lambda s:' '.join(s.lower().split()).rstrip('.')
STOP=set('the a an of to or and in on for with by that is are as at from it its be being used use one any other than into such which who when where'.split())
words=lambda s:{w for w in re.findall('[a-z]+',s.lower()) if len(w)>2 and w not in STOP}
def chain(rows,head):
 previous='0'*64
 for r in rows:
  rr=dict(r); actual=rr.pop('row_sha256');assert rr['previous_sha256']==previous
  assert sha(canonical(rr))==actual;previous=actual
  if 'reply' in rr:
   assert sha(rr['reply'].encode())==rr['reply_sha256']
   assert rr['exact']==(normalize(rr['expected']) in normalize(rr['reply']))
   overlap=sorted((words(rr['expected']) & words(rr['reply']))-{rr['word']})
   assert rr['overlap_words']==overlap and rr['meaning_overlap_diagnostic']==(len(overlap)>=2)
 assert previous==head

def eval_summary(rows):
 by={}
 for arm in ('source_context','no_context'):
  r=[x for x in rows if x['arm']==arm];assert len(r)==8
  by[arm]={'exact':sum(x['exact'] for x in r),'overlap_hits':sum(x['meaning_overlap_diagnostic'] for x in r),'target_survived_tokenization':sum(x['expected_survived_decoding'] for x in r),'definition_example_prefix':sum(x['form']=='definition' and x['reply'].lstrip().startswith('Example:') for x in r)}
 return by
baseline=json.loads((ROOT/'baseline.json').read_text());chain(baseline['rows'],baseline['chain_head']);assert sha(canonical(baseline['plan']))==baseline['plan_sha256'];assert baseline['dropped']==0
output={'schema':'zeref-dictionary-copy-corrective-audit/v1','baseline':eval_summary(baseline['rows']),'arms':{}}
train_order=None;support_sha=None
for arm in ('last1','last4'):
 d=json.loads((ROOT/(arm+'.json')).read_text());j=d['journal'];chain(j,d['chain_head']);assert d['checkpoint']==baseline['checkpoint'] and d['evaluation_plan_sha256']==baseline['plan_sha256'];assert d['evaluation_plan']==baseline['plan'] and d['prior_evidence_chain_head']==baseline['chain_head'];assert sha(canonical(d['train_plan']))==d['train_plan_sha256'];assert d['dropped']==0
 t=[r for r in j if r['kind']=='training'];ev=[r for r in j if r['kind']=='evaluation'];assert len(t)==48 and all(r['accepted'] and not r['durable_cache'] for r in t);assert len(ev)==16
 for train_key,eval_key in (('word','word'),('question','prompt'),('answer','expected')):assert not ({r[train_key] for r in d['train_plan']}&{r[eval_key] for r in d['evaluation_plan']})
 order=[(r['word'],r['form'],r['question_sha256']) for r in t]
 if train_order is None:train_order=order;support_sha=d['train_plan_sha256']
 else:assert order==train_order and d['train_plan_sha256']==support_sha
 before=d['parameter_hashes_before'];after=d['parameter_hashes_after'];changed={k for k in before if before[k]!=after[k]};assert changed==set(d['changed_tensor_names']) and changed<=set(d['tuned_names']);assert d['base_weights_sha256_after']==d['base_weights_sha256_before'];assert d['untuned_tensors_unchanged']==len(set(before)-set(d['tuned_names']))
 groups=collections.defaultdict(list)
 for r in t:groups[(r['word'],r['form'])].append(r['loss'])
 repeats=[v for v in groups.values() if len(v)>1]
 output['arms'][arm]={'accepted_optimizer_steps':len(t),'support_rows':len(d['train_plan']),'repeat_groups':len(repeats),'repeat_mean_first_CE':statistics.mean(v[0] for v in repeats),'repeat_mean_last_CE':statistics.mean(v[-1] for v in repeats),'changed_tensors':len(changed),'untuned_tensors_unchanged':d['untuned_tensors_unchanged'],'source_checkpoint_bytes_unchanged':True,'evaluation':eval_summary(ev),'journal_rows':len(j),'journal_head':d['chain_head']}
output['matched_support_plan_sha256']=support_sha;output['all_journal_rows']=len(baseline['rows'])+sum(v['journal_rows'] for v in output['arms'].values());output['dropped']=0
print(json.dumps(output,indent=2,sort_keys=True))
