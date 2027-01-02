"""Apply the same isolated retention comparison to exact screened TAUGHT rows.
The prior measured prompt shapes are scored only, except an original source
question already present in the approved row (reported as original, not heldout).
No evaluation answer is read to construct the training rows; only exact source.
"""
import argparse,hashlib,json,sys
from pathlib import Path
import zeref_c139_fact_retention_guard as run
from zeref_self_study_training import validate_self_study_row
SOURCE_COMMIT='23d80b3ac29d91cb7425bf86145884d781f4a9e3'
RAW='cd6954412ef217a91b15989d74e07619b949d2ec8aaf6c002f62f623d4eef8a9'
SUPPORT=('Explain the term {name} in a brief factual answer.','Teach a newcomer about {name}.','Before changing subjects, give a clear definition of {name}.')
KEYWORDS={'caterpillar':('larva','butterfly'),'passenger':('person','travel'),'cosmos':('universe','system'),'harvest':('gather','crop'),'brave':('strong','fear'),'patient':('willing','wait')}
def normalize(s):return ' '.join(''.join(c if c.isalnum() or c.isspace() else ' ' for c in s.lower()).split())
def sha(x):return hashlib.sha256(x).hexdigest()
def plan(receipt,source,oracle):
 outer=json.loads(receipt.read_bytes());raw=outer['raw_receipt_json'].encode()
 assert sha(raw)==RAW==outer['raw_receipt_sha256'] and outer['checkpoint_sha256']==run.PIN
 rep=json.loads(raw);held=set(json.loads(oracle.read_bytes())['hashes'])
 by={sha(x):json.loads(x) for x in source.read_bytes().splitlines() if x.strip()}
 taught=[]
 for x in rep['plan']['taught']:
  assert x['source_commit']==SOURCE_COMMIT
  src=by[x['source_row_sha256']];assert validate_self_study_row(src) and src['assistant']==x['reference']
  topic=x['topic'];original=src['user'];support=[original]+[f.format(name=topic) for f in SUPPORT]
  assert len(set(map(normalize,support)))==len(support)
  assert all(sha(normalize(s).encode()) not in held for s in support)
  query=[q for q in x['prompts'].values() if normalize(q) not in set(map(normalize,support))]
  assert len(query)>=4
  assert not set(map(normalize,support)).intersection(map(normalize,query))
  taught.append(dict(name=topic,answer=' '+src['assistant'].strip(),keywords=KEYWORDS[topic],role='taught',source_row_sha256=x['source_row_sha256'],source_commit=SOURCE_COMMIT,license=src['license'],origin=src['origin'],support=[run.frame(s) for s in support],queries=[run.frame(q) for q in query],original_question=original,oracle_sha256=sha(oracle.read_bytes())))
 control=[]
 for x in rep['plan']['control']:
  topic=x['topic'];control.append(dict(name=topic,answer=' '+x['reference'].strip(),keywords=KEYWORDS[topic],role='control',support=[run.frame('Teaching example for '+topic+' (not trained):')],queries=[run.frame(q) for q in x['prompts'].values()]))
 wash=old_plan()['wash']
 support_set={normalize(q) for r in taught+wash for q in r['support']}
 query_set={normalize(q) for r in taught+control+wash for q in r['queries']}
 assert not support_set&query_set
 return dict(taught=taught,control=control,wash=wash)
old_plan=run.plan
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('checkpoint');p.add_argument('out');p.add_argument('--receipt',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--oracle',type=Path,required=True);a=p.parse_args()
 run.plan=lambda:plan(a.receipt,a.source,a.oracle)
 # Same predetermined finite-loss guard, no test-derived policy changes.
 sys.argv=[sys.argv[0],a.checkpoint,a.out,'--acquire','192','--interference','320']
 run.main()
