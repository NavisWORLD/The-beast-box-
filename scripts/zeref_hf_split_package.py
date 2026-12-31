"""Package a pinned alternate HF split release after actual worker proof.

Does not mutate normal brain manifest, original weights, pin or Pages.
"""
import argparse,hashlib,json,re
from pathlib import Path
HEX=re.compile(r'^[0-9a-f]{64}$')
CHUNK=32*1024*1024
HF_SOURCE='3347ba877d70f90deb4921e9f8858462ba6eb79f'
HF_SHA='09736aaa6daeb5f4d775dc888f6ace70b356935860ac08a473da3dfbeb76cd35'
def digest(data):return hashlib.sha256(data).hexdigest()
def file_sha(p):
 h=hashlib.sha256()
 with Path(p).open('rb') as f:
  for b in iter(lambda:f.read(1<<20),b''):h.update(b)
 return h.hexdigest()
def make(root,pin_path,base_manifest,out,run_id,head):
 root=Path(root);out=Path(out);pin=json.loads(Path(pin_path).read_text());base=json.loads(Path(base_manifest).read_text())
 sha=pin['checkpoint_sha256'];step=pin['training_steps'];p=base['provenance']
 if not HEX.fullmatch(sha) or p['checkpoint_sha256']!=sha or p['training_steps']!=step:raise ValueError('current monolithic manifest and pin differ')
 exp=json.loads((root/'split-shadow/export-receipt.json').read_text());pass_r=json.loads((root/'hf-loop-pass.onnx.receipt.json').read_text())
 if exp['checkpoint']!=sha or pass_r['source_revision']!=HF_SOURCE or pass_r['source_sha256']!=HF_SHA or len(pass_r['cases'])!=12 or pass_r['max_absolute']>2e-5:raise ValueError('split export proof mismatch')
 w_path=root/'worker-proof.json';w=json.loads(w_path.read_text())
 if w.get('error') or w.get('checkpoint')!=sha or not w.get('guestIsolation') or not w.get('realmTeardown') or not w.get('stagedTransfer') or w.get('productionRouted') is not False or w.get('durableWrites')!=0 or len(w.get('results',[]))!=2:
  raise ValueError('actual dedicated worker proof missing')
 if sum(x['selectedTokensEvaluated'] for x in w['results'])!=8 or not w['core']['scratchEqual'] or not w['core']['initialUnchanged']:raise ValueError('worker native token receipt')
 c=w['core']['accounting']
 if c['evaluatedSelectedTokens']!=c['selectedTokens'] or c['diagnosticPositions']!=c['evaluatedPositions'] or not w['core']['loop46']['executedPassesMeasured']:raise ValueError('worker core accounting')
 if not isinstance(run_id,str) or not run_id.isdigit() or not re.fullmatch(r'[0-9a-f]{40}',head):raise ValueError('runner identity')
 paths={
  'pre':(root/'split-shadow/native-pre-loop.onnx',exp['graphs']['native-pre-loop.onnx']),
  'pass':(root/'hf-loop-pass.onnx',{'bytes':pass_r['bytes'],'sha256':pass_r['onnx_sha256']}),
  'post':(root/'split-shadow/native-post-loop.onnx',exp['graphs']['native-post-loop.onnx'])}
 out.mkdir(parents=True,exist_ok=False);aggregate=hashlib.sha256();total=0;graphs={}
 for name,(path,source) in paths.items():
  if path.stat().st_size!=source['bytes'] or file_sha(path)!=source['sha256']:raise ValueError('export bytes changed')
  chunks=[]
  with path.open('rb') as f:
   for i,b in enumerate(iter(lambda:f.read(CHUNK),b'')):
    fn=f'hf-{name}.onnx.part{i:02d}'
    (out/fn).write_bytes(b);aggregate.update(b);total+=len(b)
    chunks.append({'file':fn,'bytes':len(b),'sha256':digest(b)})
  graphs[name]={'bytes':source['bytes'],'sha256':source['sha256'],'chunks':chunks}
 (out/'worker-proof.json').write_bytes(w_path.read_bytes())
 manifest={'schema':'zeref-hf-split-release/v1','label':'DERIVED','checkpoint_sha256':sha,'training_steps':step,'release_tag':f'zeref-hf-split-{step}-{sha[:12]}','base_parameters':exp['base_parameters'],'sidecar_parameters':622679,'total_parameters':exp['base_parameters']+622679,'hf_source_revision':HF_SOURCE,'hf_source_sha256':HF_SHA,'worker_revision':w['workerRevision'],'mode':'hard','passes':4,'tau':.9,'dims':base['dims'],'tokenizer_sha256':base['tokenizer']['sha256'],'monolithic_onnx_sha256':base['onnx']['sha256'],'graphs':graphs,'aggregate':{'bytes':total,'sha256':aggregate.hexdigest(),'order':['pre','pass','post']},'proof':{'run_id':run_id,'head_sha':head,'worker_file':'worker-proof.json','worker_sha256':file_sha(w_path),'worker_cases':2,'worker_selected_tokens_evaluated':8,'guest_isolated':True,'terminal_core_verified':True,'staged_worker_transfer':True,'physical_iphone_verified':False,'durable_writes':0},'production_routed':False}
 (out/'manifest.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
 return manifest
def verify(root,pin_path,base_path):
 root=Path(root);pin=json.loads(Path(pin_path).read_text());base=json.loads(Path(base_path).read_text());m=json.loads((root/'manifest.json').read_text())
 if m['schema']!='zeref-hf-split-release/v1' or m['checkpoint_sha256']!=pin['checkpoint_sha256'] or m['training_steps']!=pin['training_steps'] or m['checkpoint_sha256']!=base['provenance']['checkpoint_sha256'] or m['training_steps']!=base['provenance']['training_steps'] or m['monolithic_onnx_sha256']!=base['onnx']['sha256'] or m['tokenizer_sha256']!=base['tokenizer']['sha256'] or m['dims']!=base['dims']:raise ValueError('alternate release stale or mismatched')
 if m['release_tag']!=f"zeref-hf-split-{m['training_steps']}-{m['checkpoint_sha256'][:12]}" or m['hf_source_revision']!=HF_SOURCE or m['hf_source_sha256']!=HF_SHA or m['mode']!='hard' or m['passes']!=4 or m['tau']!=.9 or m['production_routed'] is not False:raise ValueError('split identity mismatch')
 proof=root/'worker-proof.json';w=json.loads(proof.read_text());pr=m['proof']
 if pr['worker_file']!=proof.name or file_sha(proof)!=pr['worker_sha256'] or w['checkpoint']!=m['checkpoint_sha256'] or w['workerRevision']!=m['worker_revision'] or w.get('error') or not w['guestIsolation'] or not w['realmTeardown'] or not w['stagedTransfer'] or w['durableWrites']!=0 or w['productionRouted'] is not False or len(w['results'])!=2 or sum(x['selectedTokensEvaluated'] for x in w['results'])!=8 or not w['core']['scratchEqual'] or not w['core']['initialUnchanged']:raise ValueError('worker proof mismatch')
 if set(m['graphs'])!={'pre','pass','post'} or m['aggregate']['order']!=['pre','pass','post']:raise ValueError('graph inventory')
 agg=hashlib.sha256();total=0;listed={'manifest.json','worker-proof.json'}
 for n in m['aggregate']['order']:
  g=m['graphs'][n];h=hashlib.sha256();size=0
  for i,ch in enumerate(g['chunks']):
   name=f'hf-{n}.onnx.part{i:02d}'
   if ch['file']!=name or not 0<ch['bytes']<=CHUNK or name in listed:raise ValueError('chunk inventory')
   b=(root/name).read_bytes()
   if len(b)!=ch['bytes'] or digest(b)!=ch['sha256']:raise ValueError('chunk integrity '+name)
   h.update(b);agg.update(b);size+=len(b);total+=len(b);listed.add(name)
  if size!=g['bytes'] or h.hexdigest()!=g['sha256']:raise ValueError('graph integrity')
 if total!=m['aggregate']['bytes'] or agg.hexdigest()!=m['aggregate']['sha256'] or set(x.name for x in root.iterdir())!=listed:raise ValueError('aggregate/inventory integrity')
 return m
if __name__=='__main__':
 p=argparse.ArgumentParser();sub=p.add_subparsers(dest='cmd',required=True)
 a=sub.add_parser('make');a.add_argument('root');a.add_argument('pin');a.add_argument('base');a.add_argument('out');a.add_argument('run_id');a.add_argument('head')
 a=sub.add_parser('verify');a.add_argument('root');a.add_argument('pin');a.add_argument('base')
 a=p.parse_args();m=make(a.root,a.pin,a.base,a.out,a.run_id,a.head) if a.cmd=='make' else verify(a.root,a.pin,a.base)
 print(m['release_tag'],m['aggregate'])
