"""Real Chromium/WASM shadow parity, never a physical Safari or live routing claim."""
import argparse, hashlib, json, shutil, tempfile, time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from playwright.sync_api import sync_playwright

parser=argparse.ArgumentParser()
parser.add_argument('--graph',type=Path,required=True)
parser.add_argument('--reference',type=Path,required=True)
parser.add_argument('--ort-dir',type=Path,required=True)
parser.add_argument('--out',type=Path,required=True)
a=parser.parse_args(); sha=hashlib.sha256(a.graph.read_bytes()).hexdigest()
with tempfile.TemporaryDirectory(prefix='zeref-storage-browser-') as tmp:
    root=Path(tmp);shutil.copyfile(a.graph,root/'model.onnx');shutil.copyfile(a.reference,root/'reference.json')
    shutil.copytree(a.ort_dir,root/'ort')
    (root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>Zeref storage shadow parity</title><script type="module" src="probe.mjs"></script>')
    (root/'probe.mjs').write_text('''import * as ort from './ort/ort.wasm.min.mjs';
ort.env.wasm.wasmPaths=new URL('./ort/',import.meta.url).href;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
const hex=b=>Array.from(new Uint8Array(b),x=>x.toString(16).padStart(2,'0')).join('');
async function run(){let bytes=new Uint8Array(await (await fetch('model.onnx')).arrayBuffer());const sha=hex(await crypto.subtle.digest('SHA-256',bytes));const size=bytes.length;const ref=await (await fetch('reference.json')).json();const t0=performance.now();const session=await ort.InferenceSession.create(bytes,{executionProviders:['wasm'],graphOptimizationLevel:'disabled',executionMode:'sequential',intraOpNumThreads:1,interOpNumThreads:1,enableCpuMemArena:false,enableMemPattern:false});bytes=null;const loadMs=performance.now()-t0;
const zero=()=>({pk:new ort.Tensor('float32',new Float32Array(0),[46,1,4,0,64]),pv:new ort.Tensor('float32',new Float32Array(0),[46,1,4,0,64]),ps:new ort.Tensor('float32',new Float32Array(0),[46,1,0,54]),fast:new ort.Tensor('float32',new Float32Array(1024),[1,32,32])});
async function generate(prompt){let cache=zero(),ids=prompt,tokens=[];const condition62=new ort.Tensor('float32',new Float32Array(62),[1,62]);try{for(let k=0;k<64;k++){const t=new ort.Tensor('int64',BigInt64Array.from(ids,BigInt),[1,ids.length]);let o;try{o=await session.run({ids:t,condition62,...cache})}finally{t.dispose()}const logits=Float32Array.from(o.logits.data);o.logits.dispose();for(const v of Object.values(cache))v.dispose();cache={pk:o.nk,pv:o.nv,ps:o.ns,fast:o.nfast};for(const j of new Set(tokens))logits[j]=logits[j]>0?logits[j]/1.15:logits[j]*1.15;if(tokens.length>=3){const x=tokens.at(-2),y=tokens.at(-1);for(let j=0;j<tokens.length-2;j++)if(tokens[j]===x&&tokens[j+1]===y)logits[tokens[j+2]]=-Infinity;}let best=0;for(let j=1;j<logits.length;j++)if(logits[j]>logits[best])best=j;tokens.push(best);if(best===2)break;ids=[best];}return tokens;}finally{condition62.dispose();for(const v of Object.values(cache))v.dispose();}}
const rows=[];try{for(const r of ref.greedy){const t=performance.now(),actual=await generate(r.prompt_ids);rows.push({prompt:r.text,reference:r.torch_ids,actual,same:JSON.stringify(actual)===JSON.stringify(r.torch_ids),ms:performance.now()-t});}}finally{await session.release()}return {sha,bytes:size,loadMs,rows,exact:rows.filter(x=>x.same).length,total:rows.length,jsHeapBytes:performance.memory?.usedJSHeapSize??null,label:'Actual Chromium WASM, phone-size viewport on desktop, JS heap not process/RAM peak, shadow only'};}
run().then(x=>window.__shadowResult=x,e=>window.__shadowError=String(e?.stack||e));''')
    server=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=root));Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch();page=browser.new_page(viewport={'width':390,'height':844});nav=[];crashes=[]
            page.goto(f'http://127.0.0.1:{server.server_port}/index.html');page.on('framenavigated',lambda frame: nav.append(frame.url) if frame==page.main_frame else None);page.on('crash',lambda _:crashes.append(True))
            deadline=time.monotonic()+240
            result=None
            while time.monotonic()<deadline:
                state=page.evaluate('({result:window.__shadowResult??null,error:window.__shadowError??null})')
                if state['error']:raise RuntimeError(state['error'])
                if state['result']:result=state['result'];break
                page.wait_for_timeout(250)
            assert result is not None,'real browser parity timed out';result.update({'navigationCount':len(nav),'crashCount':len(crashes),'physicalDevice':False})
            a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
            assert result['sha']==sha and result['exact']==result['total']==9 and not nav and not crashes
            browser.close()
    finally:server.shutdown()
