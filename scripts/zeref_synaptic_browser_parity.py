"""Run exported research decoder head through actual Chromium WASM."""
import argparse,json,shutil,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright

HTML='''<!doctype html><meta charset="utf-8"><title>Native context head parity</title><script type="module">
import * as ort from './ort/ort.wasm.min.mjs';
ort.env.wasm.numThreads=1;ort.env.wasm.wasmPaths=new URL('./ort/',location.href).href;
try{
 const f=await(await fetch('./fixture.json')).json();const s=await ort.InferenceSession.create('./head.onnx',{executionProviders:['wasm'],executionMode:'sequential',graphOptimizationLevel:'disabled'});
 const n=f.hidden.length;const o=await s.run({hidden:new ort.Tensor('float32',Float32Array.from(f.hidden.flat()),[n,256]),residual:new ort.Tensor('float32',Float32Array.from(f.residual.flat()),[n,256])});let diff=0,match=0;for(let i=0;i<n;i++){let top=0;for(let j=0;j<4096;j++){let z=o.logits.data[i*4096+j];diff=Math.max(diff,Math.abs(z-f.gold[i][j]));if(z>o.logits.data[i*4096+top])top=j;}if(top===f.argmax[i])match++;}window.result={max_logit_error:diff,argmax_parity:match+'/'+n,wasm:true,scope:'experimental decoder head only, not full production browser mouth'};await s.release();
}catch(e){window.result={error:String(e)}}
</script>'''

def run(directory,ort_dir,chromium=None):
 p=Path(directory);shutil.copytree(ort_dir,p/'ort',dirs_exist_ok=True);(p/'index.html').write_text(HTML)
 s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(p)));threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as pw:
   args={'args':['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--single-process']};
   if chromium:args['executable_path']=chromium
   b=pw.chromium.launch(**args);pg=b.new_page(viewport={'width':390,'height':844});errors=[];pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto(f'http://127.0.0.1:{s.server_port}/');pg.wait_for_function('window.result!==undefined',timeout=120000);r=pg.evaluate('window.result');r['page_errors']=errors;assert r.get('argmax_parity')=='8/8' and r.get('max_logit_error',1)<1e-4 and not errors,r;(p/'browser.json').write_text(json.dumps(r,sort_keys=True)+'\n');print(r);b.close()
 finally:s.shutdown()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('ort_dir');p.add_argument('--chromium');a=p.parse_args();run(a.directory,a.ort_dir,a.chromium)
