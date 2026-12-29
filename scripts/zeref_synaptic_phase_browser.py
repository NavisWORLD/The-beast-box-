"""Actual browser dynamic support-phase selection with one native base pass/token.
Uses experimental graph hidden output and the same native stateless decoder head.
No live routing, teacher voice, token forcing or production manifest changes.
"""
import argparse,json,shutil,threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright
HTML='''<!doctype html><meta charset="utf-8"><title>Native phase retrieval parity</title><script type="module">
import * as ort from './ort/ort.wasm.min.mjs';ort.env.wasm.numThreads=1;ort.env.wasm.wasmPaths=new URL('./ort/',location.href).href;
const ten=(type,data,dims)=>new ort.Tensor(type,data,dims);const cosine=(a,b)=>{let xy=0,aa=0,bb=0;for(let j=0;j<a.length;j++){xy+=a[j]*b[j];aa+=a[j]*a[j];bb+=b[j]*b[j];}return xy/Math.max(1e-12,Math.sqrt(aa*bb));};
try {const f=await(await fetch('./phase-fixture.json')).json();const opt={executionProviders:['wasm'],executionMode:'sequential',graphOptimizationLevel:'disabled'};const step=await ort.InferenceSession.create('./step-hidden.onnx',opt),head=await ort.InferenceSession.create('./head.onnx',opt);let count=0,maxerr=0,maxphase=0,passes=0,results=[];for(const row of f.fixtures){let k=ten('float32',new Float32Array(0),[46,1,4,0,64]),v=ten('float32',new Float32Array(0),[46,1,4,0,64]),st=ten('float32',new Float32Array(0),[46,1,0,54]),fast=ten('float32',new Float32Array(1024),[1,32,32]),ids=row.ids,got=[];const cond=ten('float32',new Float32Array(62),[1,62]),zero=ten('float32',new Float32Array(256),[1,256]);for(let t=0;t<row.tokens.length;t++){const o=await step.run({ids:ten('int64',BigInt64Array.from(ids.map(BigInt)),[1,ids.length]),pk:k,pv:v,ps:st,fast,condition62:cond,residual:zero});passes++;const h=o.native_hidden_last.data;const logits=row.phase_keys.map(z=>cosine(h,z)/.05);const max=Math.max(...logits),ex=logits.map(z=>Math.exp(z-max)),sum=ex.reduce((a,b)=>a+b,0),att=ex.map(z=>z/sum);for(let j=0;j<2;j++)maxphase=Math.max(maxphase,Math.abs(att[j]-row.phase_weights[t][j]));const r=Float32Array.from({length:256},(_,j)=>row.gate*(att[0]*row.phase_values[0][j]+att[1]*row.phase_values[1][j]));const mr=ten('float32',r,[1,256]);const out=await head.run({hidden:o.native_hidden_last,residual:mr});let top=0;for(let j=0;j<4096;j++){const x=out.logits.data[j];maxerr=Math.max(maxerr,Math.abs(x-row.gold[t][j]));if(x>out.logits.data[top])top=j;}got.push(top);if(top===row.tokens[t])count++;for(const a of [k,v,st,fast,o.logits,o.native_hidden_last,mr,out.logits])a.dispose();k=o.nk;v=o.nv;st=o.ns;fast=o.nfast;if(top===2)break;ids=[top];}results.push({arm:row.arm,expected:row.tokens,actual:got,exact:JSON.stringify(got)===JSON.stringify(row.tokens)});for(const a of [k,v,st,fast,cond,zero])a.dispose();}await head.release();await step.release();window.result={scope:'full native WASM plus stateless tied decoder head, state-keyed support latent',argmax_matches:count,expected_steps:f.fixtures.reduce((a,b)=>a+b.tokens.length,0),base_passes:passes,max_logit_error:maxerr,max_phase_error:maxphase,results};}catch(e){window.result={error:String(e)}}
</script>'''
def run(directory,ort_dir,chromium=None):
 p=Path(directory);shutil.copytree(ort_dir,p/'ort',dirs_exist_ok=True);(p/'index.html').write_text(HTML);s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(p)));threading.Thread(target=s.serve_forever,daemon=True).start()
 try:
  with sync_playwright() as pw:
   args={'args':['--no-sandbox','--disable-dev-shm-usage','--disable-gpu','--single-process']};
   if chromium:args['executable_path']=chromium
   b=pw.chromium.launch(**args);pg=b.new_page(viewport={'width':390,'height':844});errors=[];pg.on('pageerror',lambda e:errors.append(str(e)));pg.goto(f'http://127.0.0.1:{s.server_port}/');pg.wait_for_function('window.result!==undefined',timeout=240000);r=pg.evaluate('window.result');r['page_errors']=errors;print(r,flush=True);assert r.get('argmax_matches')==r.get('expected_steps')==r.get('base_passes') and r.get('max_logit_error',1)<2e-3 and all(x['exact'] for x in r['results']) and not errors,r;(p/'browser.json').write_text(json.dumps(r,sort_keys=True)+'\n');b.close()
 finally:s.shutdown()
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('directory');p.add_argument('ort_dir');p.add_argument('--chromium');a=p.parse_args();run(a.directory,a.ort_dir,a.chromium)
