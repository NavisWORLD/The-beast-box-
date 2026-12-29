import json,hashlib,urllib.request,pathlib,concurrent.futures
def get(url): return urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Zeref validation','Cache-Control':'no-cache'}),timeout=120).read()
def save(name,data): pathlib.Path(name).write_bytes(data)
def check(data,want): assert hashlib.sha256(data).hexdigest()==want
site='https://github.com/NavisWORLD/The-beast-box-/releases/download/zeref-browser-brain-59504/'
repo='https://api.github.com/repos/NavisWORLD/The-beast-box-'
manifest=get(site+'manifest.json'); check(manifest,'9e8a33206f5db32edd7b32e8ae28e50acd13f1d4821b19bc829354eea20b6c43'); save('manifest.json',manifest)
m=json.loads(manifest); assert m['provenance']['training_steps']==59504
def shard(x):
 b=get(site+x['file']);assert len(b)==x['bytes'];check(b,x['sha256']);return b
with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool: joined=b''.join(pool.map(shard,m['onnx']['chunks']))
check(joined,m['onnx']['sha256']);save('zeref-step.onnx',joined);print('ONNX verified',len(joined),flush=True)
b=get(site+'tokenizer.json');check(b,m['tokenizer']['sha256']);save('tokenizer.json',b)
head='b92472df3542cd3fe7335518368edc396ef26e3c'; print('Onyxx immutable source',head,flush=True)
base='https://raw.githubusercontent.com/NavisWORLD/The-beast-box-/'
meta=get(base+head+'/zeref/onyxx-meta.json');check(meta,'2880df9f3dfa9b25e93d054e862d08bc05dc685030b4da263c914ae3e3c930a4');save('meta.json',meta);save('meta-source.json',json.dumps({'sha':head,'sha256':hashlib.sha256(meta).hexdigest()}).encode())
a=json.loads(meta); print('meta keys',list(a)); print('cond keys',list(a['cond62']))
