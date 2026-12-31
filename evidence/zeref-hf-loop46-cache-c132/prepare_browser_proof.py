"""Prepare the local-only hosted Chromium fixture from verified graph receipts."""
from pathlib import Path
import argparse,hashlib,json,shutil,urllib.request
p=argparse.ArgumentParser();p.add_argument('root');p.add_argument('fixture');a=p.parse_args()
root=Path(a.root).resolve();src=Path(a.fixture).resolve();web=root/'web'
web.mkdir(parents=True,exist_ok=False)
for n in ('index.html','proof.mjs','hf-loop46-shadow.mjs','fixtures.json'):
    shutil.copyfile(src/n,web/n)
spec={}
r=json.loads((root/'split-shadow/export-receipt.json').read_text());k=json.loads((root/'hf-loop-pass.onnx.receipt.json').read_text())
for name,path,sha in (
    ('pre','split-shadow/native-pre-loop.onnx',r['graphs']['native-pre-loop.onnx']['sha256']),
    ('post','split-shadow/native-post-loop.onnx',r['graphs']['native-post-loop.onnx']['sha256']),
    ('pass','hf-loop-pass.onnx',k['onnx_sha256'])):
    actual=hashlib.sha256((root/path).read_bytes()).hexdigest()
    if actual!=sha:raise ValueError('export receipt mismatch '+name)
    spec[name]=['../'+path,sha]
(web/'graph-spec.json').write_text(json.dumps(spec,indent=2)+'\n')
# Identical shipped browser runtime; all three assets are hash checked.
ort='https://raw.githubusercontent.com/NavisWORLD/NavisWORLD/46c3ebf3a865890e39ba09a2afb78e319c51751e/docs/zeref-brain/ort/'
pins={
 'ort-wasm-simd-threaded.mjs':(24738,'30ed0b5cd1182ede931fea448afb567d4dc705ec957af109f108a2be5f770dac3'),
 'ort-wasm-simd-threaded.wasm':(14848852,'4b884c203b0fa48d057be3332c65513ff85aa3c5bddd6946acc0fab7ecda001d'),
 'ort.wasm.min.mjs':(53725,'c21d9c326d453a4a61398270c804d5979e118540597cb0c07f7b3d64e6098234'),
}
(web/'ort').mkdir()
for n,(size,sha) in pins.items():
    with urllib.request.urlopen(ort+n,timeout=75) as response:data=response.read(size+1)
    if len(data)!=size or hashlib.sha256(data).hexdigest()!=sha:raise ValueError('ORT asset mismatch '+n)
    (web/'ort'/n).write_bytes(data)
print('Verified three exported graph hashes and three immutable ORT web runtime assets.')
