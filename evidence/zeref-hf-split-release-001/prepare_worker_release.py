"""Prepare existing Chromium proof fixture for the real dedicated worker."""
import argparse,hashlib,json,urllib.request,shutil
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('worker_fixture');a=p.parse_args()
root=Path(a.root).resolve();src=Path(a.worker_fixture).resolve();web=root/'web'
source=json.loads((src/'pages-worker-source.json').read_text());revision=source['revision']
if revision!='56c274a454994f37aaabaf70cecb517b284650d6':raise ValueError('unexpected worker revision')
for name,spec in source['files'].items():
    u='https://raw.githubusercontent.com/NavisWORLD/NavisWORLD/'+revision+'/docs/'+name
    with urllib.request.urlopen(urllib.request.Request(u,headers={'Accept-Encoding':'identity','User-Agent':'zeref-hf-release-proof'}),timeout=30) as r:b=r.read(spec['bytes']+1)
    if len(b)!=spec['bytes'] or hashlib.sha256(b).hexdigest()!=spec['sha256']:raise ValueError('worker source integrity '+name)
    dst=web/name;dst.parent.mkdir(parents=True,exist_ok=True);dst.write_bytes(b)
shutil.move(str(web/'ort'),str(web/'zeref-brain'/'ort'))
shutil.copyfile(src/'pages-worker-source.json',web/'pages-worker-source.json')
shutil.copyfile(src/'web'/'worker-proof.mjs',web/'proof.mjs')
r=json.loads((root/'split-shadow'/'export-receipt.json').read_text());k=json.loads((root/'hf-loop-pass.onnx.receipt.json').read_text())
spec={'checkpoint_sha256':r['checkpoint'],'graphs':{'pre':r['graphs']['native-pre-loop.onnx'],'post':r['graphs']['native-post-loop.onnx'],'pass':{'bytes':k['bytes'],'sha256':k['onnx_sha256']}}}
(web/'split-proof-spec.json').write_text(json.dumps(spec,indent=2)+'\n')
