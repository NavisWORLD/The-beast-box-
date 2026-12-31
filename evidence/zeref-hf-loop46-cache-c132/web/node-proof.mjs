import fs from 'node:fs/promises';
import path from 'node:path';
import * as ort from './ort/ort.wasm.min.mjs';
import {createVerifiedShadowGraphs,HFLoopShadowSession} from './hf-loop46-shadow.mjs';
ort.env.wasm.numThreads=1;
ort.env.wasm.wasmPaths=new URL('./ort/',import.meta.url).href;
const spec={
 pre:['../split-shadow/native-pre-loop.onnx','d7ab4eb4d80164defc55a142387d12a21e95cac18ef0162aab759d6de654891d'],
 pass:['../hf-loop-pass.onnx','370b512559f9b84f25e74a3b5009281568bf16c76bdc70bb77814bebeda2481e'],
 post:['../split-shadow/native-post-loop.onnx','b89ca771a8cabd0db9b2f711f420b721c47338da07c02b674527853e796ab0bd']
};
function select(logits,gen){
  let best=-Infinity,id=0;
  const seen=new Set(gen),barred=new Set();
  if(gen.length>=3)for(let i=0;i<gen.length-2;i++)if(gen[i]===gen.at(-2)&&gen[i+1]===gen.at(-1))barred.add(gen[i+2]);
  for(let j=0;j<logits.length;j++){
    let v=logits[j];if(seen.has(j))v=Math.fround(v>0?v/1.15:v*1.15);if(barred.has(j))v=-Infinity;
    if(v>best){best=v;id=j;}
  }
  return id;
}
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const data={};
for(const [n,[p,sha256]] of Object.entries(spec)){const buf=await fs.readFile(new URL(p,import.meta.url));data[n]={bytes:buf.buffer.slice(buf.byteOffset,buf.byteOffset+buf.byteLength),sha256};}
const graphs=await createVerifiedShadowGraphs(ort,data);
for(const x of Object.values(data))x.bytes=null;
const rows=JSON.parse(await fs.readFile(new URL('./fixtures.json',import.meta.url),'utf8')),results=[];
for(const f of rows){
 const scope={kind:'fixture'},session=new HFLoopShadowSession(ort,graphs,{scope,condition62:f.condition62,mode:f.mode,passes:f.passes,tau:f.tau});
 const fresh=await session.receipt(scope),gen=[],exec=[];
 let reply=await session.feed(scope,f.ids);exec.push(...reply.receipt.executedPasses);
 for(let i=0;i<f.expected.length;i++){
   const token=select(reply.logits,gen);
   if(token!==f.expected[i])throw Error('token mismatch '+f.seed+' '+f.mode+' '+i+' '+token+' != '+f.expected[i]);
   gen.push(token);reply=await session.feed(scope,[token]);exec.push(...reply.receipt.executedPasses);
 }
 if(!eq(exec,f.executed))throw Error('pass mismatch '+JSON.stringify({f,exec}));
 const end=await session.receipt(scope);
 if(end.positions!==f.ids.length+gen.length||end.passPositions.some(p=>p!==end.positions)||end.durableWrites!==0)throw Error('position mismatch');
 let wrongRejected=false;try{await session.feed({},[2]);}catch{wrongRejected=true;}
 if(!wrongRejected||fresh.positions!==0)throw Error('scope leak');
 results.push({seed:f.seed,mode:f.mode,passes:f.passes,tau:f.tau,gen,exec,positions:end.positions,selectedTokensEvaluated:gen.length,wrongRejected,fastSha256:end.fastSha256,durableWrites:0});
 session.close(scope);console.log(f.seed,f.mode,f.tau,gen);
}
const scopeA={},scopeB={},first=rows[0];
const owner=new HFLoopShadowSession(ort,graphs,{scope:scopeA,mode:'hard',tau:.01,condition62:first.condition62});
const guest=new HFLoopShadowSession(ort,graphs,{scope:scopeB,mode:'hard',tau:.01,condition62:first.condition62});
await owner.feed(scopeA,[2,3]);const g0=await guest.receipt(scopeB);
if(g0.positions!==0||g0.passPositions.some(n=>n!==0))throw Error('guest leak');
const before=await owner.receipt(scopeA);
const faulty=new HFLoopShadowSession(ort,{...graphs,post:{run:async()=>{throw Error('fixture failure');}}},{scope:scopeA,mode:'hard',tau:.01,condition62:first.condition62});
let failure=false;try{await faulty.feed(scopeA,[2,3]);}catch{failure=true;}
const after=await faulty.receipt(scopeA);
if(!failure||after.positions!==0||after.passPositions.some(n=>n!==0)||!eq(before,await owner.receipt(scopeA)))throw Error('partial commit');
owner.close(scopeA);guest.close(scopeB);faulty.close(scopeA);
const proof={scope:'Node with exact deployed ORT Web WASM assets; not browser/physical iPhone',results,guestIsolation:true,atomicFailure:true,durableWrites:0,productionRouted:false};
await fs.writeFile(new URL('../node-wasm-proof.json',import.meta.url),JSON.stringify(proof,null,2)+'\n');
for(const s of Object.values(graphs))await s.release();
console.log('PASS',results.length);
