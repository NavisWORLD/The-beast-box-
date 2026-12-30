import * as ort from './ort/ort.wasm.min.mjs';
ort.env.wasm.wasmPaths=new URL('./ort/',import.meta.url).href;ort.env.wasm.numThreads=1;ort.env.wasm.proxy=false;
const mode=new URL(location.href).searchParams.get('mode');
const ref=await (await fetch('parity-reference.json')).json();const stages=await (await fetch('segments/receipt.json')).json();const finalnames=['logits','nk','nv','ns','nfast'];
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),x=>x.toString(16).padStart(2,'0')).join('');
const options={executionProviders:['wasm'],graphOptimizationLevel:'disabled',executionMode:'sequential',intraOpNumThreads:1,interOpNumThreads:1,enableCpuMemArena:false,enableMemPattern:false};
async function session(file,digest){let data=new Uint8Array(await (await fetch(file)).arrayBuffer());if(await sha(data)!==digest)throw Error('graph sha mismatch');let s=await ort.InferenceSession.create(data,options);data=null;return s}
function zeros(){return {pk:new ort.Tensor('float32',new Float32Array(0),[46,1,4,0,64]),pv:new ort.Tensor('float32',new Float32Array(0),[46,1,4,0,64]),ps:new ort.Tensor('float32',new Float32Array(0),[46,1,0,54]),fast:new ort.Tensor('float32',new Float32Array(1024),[1,32,32])}}
async function fingerprint(t){return {shape:t.dims,type:t.type,sha:await sha(new Uint8Array(t.data.buffer,t.data.byteOffset,t.data.byteLength))}}
async function run(){
let base=null,loadMs=0,peakSampledJsHeapBytes=0;let t=performance.now();if(mode==='baseline'){base=await session('full.onnx','b5895dfe48b1eb54951bab883771b6d01482adf2ced5db73a68794426ec80d57');loadMs=performance.now()-t}
async function step(feed){if(base){return await base.run(feed)}let vals={...feed},orig=new Set(Object.values(feed));for(let pos=0;pos<stages.length;pos++){let r=stages[pos],s=await session('segments/'+r.name,r.sha256);let res;try{res=await s.run(Object.fromEntries(r.inputs.map(x=>[x,vals[x]])))}finally{await s.release();s=null}
 Object.assign(vals,res);
 peakSampledJsHeapBytes=Math.max(peakSampledJsHeapBytes,performance.memory?.usedJSHeapSize??0);
 const keep=new Set([...stages.slice(pos+1).flatMap(x=>x.inputs),...finalnames]);for(const [name,v] of Object.entries(vals)){if(!keep.has(name)){if(!orig.has(v))v.dispose();delete vals[name]}}
 
 }return vals}
const results=[];
for(let arm=0;arm<2;arm++){let cache=zeros(),ids=ref.greedy[arm].prompt_ids;let cond=new ort.Tensor('float32',Float32Array.from({length:62},(_,i)=>arm?.1*(-1)**i:0),[1,62]);for(let j=0;j<4;j++){let idsT=new ort.Tensor('int64',BigInt64Array.from(ids,BigInt),[1,ids.length]);let start=performance.now();let res=await step({ids:idsT,condition62:cond,...cache});let dt=performance.now()-start;let a=res.logits.data,best=0;for(let i=1;i<a.length;i++)if(a[i]>a[best])best=i;let fps=Object.fromEntries(await Promise.all(finalnames.map(async n=>[n,await fingerprint(res[n])])));results.push({arm,step:j,token:best,ms:dt,tensors:fps});peakSampledJsHeapBytes=Math.max(peakSampledJsHeapBytes,performance.memory?.usedJSHeapSize??0);console.log(mode,arm,j,best,dt,performance.memory?.usedJSHeapSize??null);res.logits.dispose();idsT.dispose();for(let v of Object.values(cache))v.dispose();cache=Object.fromEntries(['pk','pv','ps','fast'].map((n,i)=>[n,res[finalnames[i+1]]]));ids=[best];global.gc?.()}for(let v of Object.values(cache))v.dispose();cond.dispose()}
if(base)await base.release();

return {schema:'cst-stage-browser-shadow/v1',mode,loadMs,peakSampledJsHeapBytes,rows:results,physicalDevice:false};}
run().then(x=>window.__shadowResult=x,e=>window.__shadowError=String(e?.stack||e));
