import * as ort from './zeref-brain/ort/ort.wasm.min.mjs';
import {createIsolatedSplitSession} from './zeref-brain/isolated-session.mjs';
import {generate} from './zeref-brain/core.mjs';
const state=document.querySelector('#status'),equal=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const f32=(a,d)=>new ort.Tensor('float32',a,d),zero=n=>new Float32Array(n);
const graphSpec=await(await fetch('./graph-spec.json')).json();
const fixtures=await(await fetch('./fixtures.json')).json();
const source=await(await fetch('./pages-worker-source.json')).json();
const hashes=await(await fetch('./split-proof-spec.json')).json();
const dims={n_layers:46,n_heads:4,head_dim:64,state_width:54,hebbian_dim:32,cond_width:62,vocab_size:4096,max_seq_len:2048,eos_id:2,bos_id:1};
function initCache(fast=zero(1024)){
 return {pk:f32(zero(0),[46,1,4,0,64]),pv:f32(zero(0),[46,1,4,0,64]),ps:f32(zero(0),[46,1,0,54]),fast:f32(fast,[1,32,32])};
}
const close=t=>{try{t?.dispose?.()}catch{}};
const drop=c=>Object.values(c).forEach(close);
function select(logits,gen){
 let best=-Infinity,id=0;
 const seen=new Set(gen),barred=new Set();
 if(gen.length>=3)for(let i=0;i<gen.length-2;i++)if(gen[i]===gen.at(-2)&&gen[i+1]===gen.at(-1))barred.add(gen[i+2]);
 for(let j=0;j<logits.length;j++){let v=logits[j];if(seen.has(j))v=Math.fround(v>0?v/1.15:v*1.15);if(barred.has(j))v=-Infinity;if(v>best){best=v;id=j;}}
 return id;
}
const digest=async(data)=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',data)),x=>x.toString(16).padStart(2,'0')).join('');
async function open(){
 const loaded=[],held=[];
 const spec={schema:'zeref-hf-split-worker-shadow/v1',shadowOnly:true,checkpoint_sha256:hashes.checkpoint_sha256,graphs:hashes.graphs,mode:'hard',passes:4,tau:.9};
 const session=await createIsolatedSplitSession(spec,async name=>{
   if(!held.every(b=>b.byteLength===0))throw Error('previous page buffer still resident');
   const r=await fetch(graphSpec[name][0]);if(!r.ok)throw Error('graph fetch');
   const bytes=new Uint8Array(await r.arrayBuffer());held.push(bytes);loaded.push(name);
   if(bytes.length!==hashes.graphs[name].bytes||await digest(bytes)!==hashes.graphs[name].sha256)throw Error('page graph integrity');
   return bytes;
 },{executionProviders:['wasm'],graphOptimizationLevel:'disabled',executionMode:'sequential',intraOpNumThreads:1,interOpNumThreads:1,enableCpuMemArena:false,enableMemPattern:false});
 if(!equal(loaded,['pass','post','pre'])||!held.every(b=>b.byteLength===0)||session.isolatedWorker!==true)throw Error('staged transfer');
 return session;
}
async function replay(session,f){
 let cache=initCache(),positions=0,tokens=[],passes=[],selected=[];
 async function feed(ids){
   const t=new ort.Tensor('int64',BigInt64Array.from(ids,BigInt),[1,ids.length]),c=f32(Float32Array.from(f.condition62),[1,62]);
   let r;
   try{r=await session.run({ids:t,...cache,condition62:c});}
   finally{close(t);close(c);}
   const z=Float32Array.from(r.logits.data);close(r.logits);
   const ex=Array.from(r.loop46_executed.data),depth=Array.from(r.loop46_depth.data);
   close(r.loop46_executed);close(r.loop46_depth);
   if(ex.length!==ids.length||depth.length!==ids.length||r.nk.dims[3]!==positions+ids.length)throw Error('worker position receipt');
   passes.push(...ex);selected.push(...depth);positions+=ids.length;
   drop(cache);cache={pk:r.nk,pv:r.nv,ps:r.ns,fast:r.nfast};
   return z;
 }
 try{
   let z=await feed(f.ids);
   for(let i=0;i<f.expected.length;i++){
     const id=select(z,tokens);if(id!==f.expected[i])throw Error('worker token mismatch '+f.seed+' '+i+': '+id);
     tokens.push(id);z=await feed([id]);
   }
   if(!equal(passes,f.executed)||positions!==f.ids.length+tokens.length)throw Error('worker actual pass mismatch');
   return {seed:f.seed,tokens,executed:passes,selected,positions,selectedTokensEvaluated:tokens.length,fastHash:await digest(cache.fast.data),durableWrites:0};
 }finally{drop(cache);}
}
try{
 const cases=fixtures.filter(f=>f.mode==='hard'&&f.tau===.9);
 if(cases.length!==2||cases.some(f=>f.referenceCheckpoint!==hashes.checkpoint_sha256))throw Error('stale native reference');
 const worker=await open(),results=[];
 for(const f of cases){state.textContent='Checking actual worker '+f.seed;results.push(await replay(worker,f));}
 // Exercise actual production core's masks, primary/diagnostic cache split,
 // persisted-fast input and terminal commit. These are synthetic, no write.
 const f=cases[0],initial=new Float32Array(1024).fill(.001),before=await digest(initial);
 const opts={loop46:{executed_output:'loop46_executed'},initialFastState:initial,initialCondition:f.condition62,conditionDiagnostics:true,maxNewTokens:4,commitFinalToken:true};
 state.textContent='Checking core replay and terminal update';
 const a=await generate(ort,worker,dims,f.ids,opts),b=await generate(ort,worker,dims,f.ids,opts);
 if(!equal(a.tokenIds,b.tokenIds)||await digest(a.fastState)!==await digest(b.fastState)||await digest(initial)!==before||
   a.hebbianAccounting.evaluatedSelectedTokens!==a.hebbianAccounting.selectedTokens||
   a.hebbianAccounting.diagnosticPositions!==a.hebbianAccounting.evaluatedPositions||
   !a.loop46.executedPassesMeasured)throw Error('core scratch/terminal parity');
 const core={tokens:a.tokenIds,accounting:a.hebbianAccounting,loop46:a.loop46,fastHash:await digest(a.fastState),scratchEqual:true,initialUnchanged:true,durableWrites:0};
 await worker.release();
 // Release owner realm before opening a second guest realm. Its blank
 // state must independently match the verified guest reference exactly.
 state.textContent='Checking fresh guest worker after teardown';
 const guest=await open(),g=await replay(guest,cases[0]);await guest.release();
 if(!equal(g.tokens,results[0].tokens)||g.fastHash!==results[0].fastHash)throw Error('guest isolation');
 window.proof={scope:'actual dedicated native worker in hosted Chromium viewport 390x844; not physical Safari',workerRevision:source.revision,checkpoint:hashes.checkpoint_sha256,results,core,guest:g,guestIsolation:true,realmTeardown:true,stagedTransfer:true,durableWrites:0,productionRouted:false};
 state.textContent='PASS actual worker';
}catch(e){window.proof={error:String(e),stack:e.stack};state.textContent='FAIL '+e;}
