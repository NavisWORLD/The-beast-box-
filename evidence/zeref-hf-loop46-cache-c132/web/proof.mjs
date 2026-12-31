import * as ort from './ort/ort.wasm.min.mjs';
import {createVerifiedShadowGraphs,HFLoopShadowSession} from './hf-loop46-shadow.mjs';
ort.env.wasm.numThreads=1;
ort.env.wasm.wasmPaths=new URL('./ort/',location.href).href;
const state=document.querySelector('#status');
const spec=await (await fetch("./graph-spec.json")).json();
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
try{
 const data={};
 for(const [n,[p,sha256]] of Object.entries(spec)){state.textContent='Fetching '+n;data[n]={bytes:await (await fetch(p)).arrayBuffer(),sha256};}
 const graphs=await createVerifiedShadowGraphs(ort,data);
 for(const x of Object.values(data))x.bytes=null;
 const rows=await (await fetch('./fixtures.json')).json(),results=[];
 for(const f of rows){
   state.textContent='Verifying '+f.seed+' '+f.mode+' '+f.tau;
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
   if(!wrongRejected)throw Error('scope leak');
   if(fresh.positions!==0)throw Error('dirty guest');
   results.push({seed:f.seed,mode:f.mode,passes:f.passes,tau:f.tau,gen,exec,positions:end.positions,selectedTokensEvaluated:gen.length,wrongRejected,fastSha256:end.fastSha256,durableWrites:0});
   session.close(scope);
 }
 // A failed post graph must not commit any stage's state.
 const scopeA={},scopeB={},first=rows[0];const owner=new HFLoopShadowSession(ort,graphs,{scope:scopeA,mode:'hard',tau:.01,condition62:first.condition62});
 const guest=new HFLoopShadowSession(ort,graphs,{scope:scopeB,mode:'hard',tau:.01,condition62:first.condition62});
 await owner.feed(scopeA,[2,3]);const g0=await guest.receipt(scopeB);
 if(g0.positions!==0||g0.passPositions.some(n=>n!==0))throw Error('guest leak');
 const before=await owner.receipt(scopeA);
 const faulty=new HFLoopShadowSession(ort,{...graphs,post:{run:async()=>{throw Error('synthetic failure');}}},{scope:scopeA,mode:'hard',tau:.01,condition62:first.condition62});
 let failure=false;try{await faulty.feed(scopeA,[2,3]);}catch{failure=true;}
 const after=await faulty.receipt(scopeA);
 if(!failure||after.positions!==0||after.passPositions.some(n=>n!==0))throw Error('partial commit after failure');
 if(!eq(before,await owner.receipt(scopeA)))throw Error('owner polluted');
 owner.close(scopeA);guest.close(scopeB);faulty.close(scopeA);
 window.proof={scope:'local synthetic Chromium viewport, wasm real graphs, not physical iPhone',results,guestIsolation:true,atomicFailure:true,durableWrites:0,productionRouted:false};
 state.textContent='PASS '+results.length;
}catch(e){window.proof={error:String(e),stack:e.stack};state.textContent='FAIL '+e;}
