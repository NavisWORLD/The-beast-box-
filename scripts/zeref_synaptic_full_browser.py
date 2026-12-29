"""Full experimental native graph local WASM parity, no production route."""
import argparse,json,shutil,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright
HTML='''<!doctype html><meta charset="utf-8"><title>Experimental full native context graph parity</title><script type="module">
import * as ort from './ort/ort.wasm.min.mjs';ort.env.wasm.numThreads=1;ort.env.wasm.wasmPaths=new URL('./ort/',location.href).href;
const tensor=(type,data,dims)=>new ort.Tensor(type,data,dims);
try {const f=await(await fetch('./fixture.json')).json();const session=await ort.InferenceSession.create('./step.onnx',{executionProviders:['wasm'],executionMode:'sequential',graphOptimizationLevel:'disabled'});let count=0,maxerr=0,results=[];for(const row of f.fixtures){let k=tensor('float32',new Float32Array(0),[46,1,4,0,64]),v=tensor('float32',new Float32Array(0),[46,1,4,0,64]),st=tensor('float32',new Float32Array(0),[46,1,0,54]),fast=tensor('float32',new Float32Array(1024),[1,32,32]),ids=row.ids,got=[];const cond=tensor('float32',new Float32Array(62),[1,62]),r=tensor('float32',Float32Array.from(row.residual),[1,256]);for(let t=0;t<row.tokens.length;t++){const o=await session.run({ids:tensor('int64',BigInt64Array.from(ids.map(BigInt)),[1,ids.length]),pk:k,pv:v,ps:st,fast,condition62:cond,residual:r});let top=0;for(let j=0;j<4096;j++){const z=o.logits.data[j];maxerr=Math.max(maxerr,Math.abs(z-row.torch_logits[t][j]));if(z>o.logits.data[top])top=j;}got.push(top);if(top===row.tokens[t])count++;for(const a of [k,v,st,fast])a.dispose();k=o.nk;v=o.nv;st=o.ns;fast=o.nfast;o.logits.dispose();if(top===2)break;ids=[top];}results.push({arm:row.arm,expected:row.tokens,actual:got,exact:JSON.stringify(got)===JSON.stringify(row.tokens)});for(const a of [k,v,st,fast,cond,r])a.dispose();}await session.release();window.result={scope:'experimental full native graph, explicit residual, local WASM',argmax_matches:count,expected_steps:f.fixtures.reduce((a,b)=>a+b.tokens.length,0),max_logit_error:maxerr,results};}catch(e){window.result={error:String(e)}}
</script>'''
def run(directory,ort_dir,chromium=None):
 p=Path(directory);shutil.copytree(ort_dir,p/'ort',dirs_exist_ok=True);(p/'index.html').write_text(HTML);s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(p)));threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as pw:
   args={'args':['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--single-process']};
   if chromium:args['executable_path']=chromium
   b=pw.chromium.launch(**args);pg=b.new_page(viewport={'width':390,'height':844});errors=[];pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto(f'http://127.0.0.1:{s.server_port}/');pg.wait_for_function('window.result!==undefined',timeout=240000);r=pg.evaluate('window.result');r['page_errors']=errors;print(r,flush=True);assert r.get('argmax_matches')==r.get('expected_steps') and r.get('max_logit_error',1)<2e-3 and all(x['exact'] for x in r['results']) and not errors,r;(p/'browser.json').write_text(json.dumps(r,sort_keys=True)+'\n');b.close()
 finally:s.shutdown()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('ort_dir');p.add_argument('--chromium');a=p.parse_args();run(a.directory,a.ort_dir,a.chromium)
