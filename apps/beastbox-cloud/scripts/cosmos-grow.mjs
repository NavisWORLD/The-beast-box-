#!/usr/bin/env node
/**
 * Per-beast cosmos growth (runs inside .github/workflows/zeref-diary-loop.yml).
 *   node scripts/cosmos-grow.mjs plan <plan.json>                 round-robin batch of opted-in beasts
 *   node scripts/cosmos-grow.mjs apply <plan.json> <receipts.json> one tick per planned beast
 *   node scripts/cosmos-grow.mjs mirror-zeref <diary-dir>          copy Zeref's repo diary into beasts/<zeref>/
 * Storage prefers account key, then connection string, account SAS, or container SAS URL. Values are never printed.
 * Without it every command exits 0 with "storage not configured".
 * A resolved target outside the pinned azurequantumb0ab/beastbox peer exits 1,
 * and an auth failure (401/403) on every pinned credential exits 1 as well.
 * Other command errors still exit 0; the loop keeps Zeref's repo diary either way.
 */
import {existsSync,readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {primaryStorageConfig,storagePeerConfig} from '../lib/cosmos/azure-blob.mjs';
import {applyBatch,mirrorZerefToPeers,planBatch} from '../lib/cosmos/cosmos-store.mjs';
import {ZEREF_PROFILE} from '../lib/zeref/zeref-mind.mjs';

const [cmd,a,b]=process.argv.slice(2);
let cfg=null;
try{
 // Each command selects its own explicitly pinned peer. Per-beast growth
 // uses peer A; Zeref's canonical mirror uses peer B. Resolving peer A at
 // process startup must never block or redirect the peer-B mirror.
 cfg=cmd==='mirror-zeref'?null:primaryStorageConfig();
}catch(error){
 // A pinned-peer mismatch or invalid credential fails loudly without
 // exposing any credential material.
 if(error?.code==='STORAGE_PIN_MISMATCH'){
  console.log('COSMOS_STORAGE_PIN_MISMATCH the resolved storage target is not the pinned peer for this command.');
 }else{
  console.log('COSMOS_STORAGE_CREDENTIAL_INVALID '+String(error?.code||'UNKNOWN')+' a configured storage credential is invalid.');
 }
 process.exit(1);
}
const batch=Math.max(1,Math.min(10,Number(process.env.COSMOS_BATCH)||6));
if(cfg&&cmd!=='mirror-zeref'){
 const target=new URL(cfg.containerUrl);
 console.log('COSMOS_STORAGE_TARGET '+JSON.stringify({mode:cfg.mode,account:cfg.account||target.hostname.split('.')[0],container:cfg.container||target.pathname.split('/').filter(Boolean).at(-1)||null}));
}
if(!cfg&&cmd!=='mirror-zeref'){
 if(cmd==='plan'&&a)writeFileSync(a,JSON.stringify({configured:false,plans:[]})+'\n');
 console.log('COSMOS storage not configured (set AZURE_STORAGE_CONNECTION_STRING or AZURE_STORAGE_CONTAINER_SAS_URL); per-beast growth skipped.');
 process.exit(1);
}
try{
 if(cmd==='plan'){
  const plan=await planBatch(cfg,{batch,skip:[ZEREF_PROFILE.id]});
  writeFileSync(a,JSON.stringify({configured:true,...plan},null,1)+'\n');
  console.log('COSMOS_PLAN '+JSON.stringify({beasts:plan.plans.map(p=>p.beast_id),skipped:plan.skipped,batch}));
 }else if(cmd==='apply'){
  const plan=JSON.parse(readFileSync(a,'utf8'));
  if(!plan.configured||!plan.plans.length){console.log('COSMOS nothing to grow this tick');process.exit(0);}
  const receipts=existsSync(b)?(JSON.parse(readFileSync(b,'utf8')).receipts||[]):[];
  const done=await applyBatch(cfg,plan,receipts);
  for(const d of done)console.log('COSMOS_TICK '+JSON.stringify(d));
  if(done.some(d=>d.error))process.exitCode=1;
 }else if(cmd==='mirror-zeref'){
  // Both storage accounts are independent primary learning peers. Resolve
  // each from its own credential family, attempt both, and never let one
  // peer's missing or invalid credential suppress the other peer's write.
  const configs=[],resolution=[];
  try{
   const peerA=primaryStorageConfig();
   if(peerA)configs.push(peerA);
   else resolution.push({peer:'azurequantumb0ab',status:'NOT_CONFIGURED'});
  }catch(error){resolution.push({peer:'azurequantumb0ab',status:'FAILED',error_code:String(error?.code||'CONFIG_INVALID')});}
  try{
   const peerB=storagePeerConfig('beastcosmos');
   if(peerB)configs.push(peerB);
   else resolution.push({peer:'beastcosmos',status:'NOT_CONFIGURED'});
  }catch(error){resolution.push({peer:'beastcosmos',status:'FAILED',error_code:String(error?.code||'CONFIG_INVALID')});}
  const r=f=>readFileSync(join(a,f),'utf8');
  const payload={profile:{schema:'cosmos-beast-public/v1',id:ZEREF_PROFILE.id,name:ZEREF_PROFILE.name,
    provenance:{kind:'recorded-quantum-genome',backend:'ibm_marrakesh'}},
   stateText:r('state.json'),logText:r('diary.jsonl'),latestText:r('latest.json')};
  const results=await mirrorZerefToPeers(configs,payload);
  for(const item of [...resolution,...results])console.log('COSMOS_PEER_MIRROR '+JSON.stringify(item));
  if(!results.length||resolution.length||results.some(item=>item.status!=='PASSED'))process.exitCode=1;
 }else{console.error('usage: cosmos-grow.mjs plan|apply|mirror-zeref');process.exit(2);}
}catch(e){
 // Sanitised: status + Azure error code only. The loop keeps Zeref's repo diary either way.
 console.log('COSMOS error: '+String(e.message||e).replace(/https?:\/\/\S+/g,'[url]').slice(0,200));
 // Storage errors are not success. The diary commit has already happened
 // before the mirror step, so surfacing this failure cannot erase its history.
 process.exit(1);
}
