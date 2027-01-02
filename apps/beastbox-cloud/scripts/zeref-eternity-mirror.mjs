#!/usr/bin/env node
/**
 * Additive, append-only second-account mirror for the Zeref Eternity Loop.
 * Verifies the complete canonical diary before creating containers or writing blobs.
 * It never lists, overwrites, or deletes existing production objects.
 */
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {verifyChain} from '../lib/zeref/zeref-diary.mjs';
import {ZEREF_PROFILE} from '../lib/zeref/zeref-mind.mjs';
import {storagePeerConfig,ensureContainer,putBlob,getBlob} from '../lib/cosmos/azure-blob.mjs';

const dir=process.argv[2];
if(!dir)throw new Error('Usage: zeref-eternity-mirror.mjs <diary-dir>');
const account='cosmosq95dn3zbxi';
const container=String(process.env.COSMOSQ95DN3ZBXI_STORAGE_CONTAINER||'beastbox-eternity').trim();
// Peer C only: the resolver reads the COSMOSQ95DN3ZBXI_STORAGE_* family and
// nothing else. The old code remapped the secondary key into the shared
// AZURE_STORAGE_ACCOUNT_KEY slot for the unpinned resolver; that mapping is
// gone, so no secondary credential can ever be mistaken for a primary one.
let cfg=null;
try{
 cfg=storagePeerConfig('cosmosq95dn3zbxi');
}catch(error){
 throw new Error('Secondary Blob credential invalid: '+String(error?.code||'UNKNOWN'));
}
if(!cfg)throw new Error('Secondary Blob credentials are not configured or invalid.');
if(cfg.account!==account)throw new Error('Secondary Blob account identity mismatch.');
if(cfg.container!==container)throw new Error('Secondary Blob container mismatch.');

// Validate every source byte before any remote mutation, including container creation.
const state=JSON.parse(readFileSync(`${dir}/state.json`,'utf8'));
const lines=readFileSync(`${dir}/diary.jsonl`,'utf8').split('\n').filter(Boolean);
const entries=lines.map((line,index)=>{
  try{return JSON.parse(line);}
  catch{throw new Error('Diary JSON is invalid at line '+(index+1)+'.');}
});
const identity=state.identity;
if(identity?.beast_id!==ZEREF_PROFILE.id)throw new Error('Canonical Zeref diary identity check failed.');
const diaryIdentity=identity.beast_id;
const modelIdentity='bb-deada969';
const chain=verifyChain(entries,identity);
if(!chain.ok)throw new Error('Diary chain invalid at tick '+chain.tick+': '+chain.reason);
if(!Number.isSafeInteger(state.tick)||state.tick!==chain.tick)throw new Error('state.json tick does not match the verified diary head.');
if((state.last_entry_hash??null)!==(chain.head??null))throw new Error('state.json hash does not match the verified diary head.');
for(const entry of entries){
  if(entry.beast_id!==diaryIdentity)throw new Error('Diary identity mismatch at tick '+entry.tick+'.');
  if(!Number.isSafeInteger(entry.tick)||typeof entry.hash!=='string'||!entry.hash)throw new Error('Invalid diary event at tick '+entry.tick+'.');
}

// The mirror re-verifies every canonical event on each diary tick. Doing
// thousands of create-only PUT/GET pairs strictly sequentially made one
// transient fetch timeout fail the whole diary loop after the tick had
// already committed. Retry only transient transport/server failures (the
// create-only condition makes a retried PUT safe: if the first attempt
// landed, the retry conflicts and the existing bytes are verified), and
// bound concurrency so the full verification finishes well inside the job.
const TRANSIENT_STATUSES=new Set([408,429,500,502,503,504]);
const MIRROR_CONCURRENCY=12;
let retries=0;
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
function isTransient(error){
  return error?.name==='TimeoutError'||error?.name==='AbortError'||
    TRANSIENT_STATUSES.has(error?.status)||
    /fetch failed|network|timeout/i.test(String(error?.message||''));
}
async function retryTransient(operation,label){
  for(let attempt=1;attempt<=4;attempt++){
    try{return await operation();}
    catch(error){
      if(attempt===4||!isTransient(error))throw error;
      retries+=1;
      console.warn(`ZEREF_ETERNITY_RETRY label=${label} attempt=${attempt} error=${error?.name||error?.status||'transient'}`);
      await sleep(1000*(2**(attempt-1)));
    }
  }
}

await retryTransient(()=>ensureContainer(cfg),'ensure-container');
let created=0,alreadyPresent=0,existingVerified=0;
async function putImmutable(name,value){
  const body=JSON.stringify(value)+'\n';
  await retryTransient(async()=>{
    try{
      await putBlob(cfg,name,body,{ifNoneMatch:'*'});
      created+=1;
    }catch(error){
      if(error?.status===409||error?.status===412){
        const existing=await getBlob(cfg,name);
        if(!existing||existing.text!==body)throw new Error('Existing immutable event differs from expected payload: '+name);
        alreadyPresent+=1;existingVerified+=1;return;
      }
      throw error;
    }
  },'put-immutable');
}
let nextEntry=0;
async function mirrorWorker(){
  while(nextEntry<entries.length){
    const entry=entries[nextEntry++];
    const payload={schema:'beastbox-eternity-event/v1',identity:diaryIdentity,diary_identity:diaryIdentity,model_identity:modelIdentity,tick:entry.tick,hash:entry.hash,entry};
    const digest=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
    await putImmutable(`zeref/events/${String(entry.tick).padStart(12,'0')}-${digest}.json`,payload);
  }
}
await Promise.all(Array.from(
  {length:Math.min(MIRROR_CONCURRENCY,entries.length)},
  ()=>mirrorWorker()
));
const checkpoint={schema:'beastbox-eternity-checkpoint/v1',identity:diaryIdentity,diary_identity:diaryIdentity,model_identity:modelIdentity,tick:state.tick,head_hash:state.last_entry_hash||null,state};
const checkpointHash=createHash('sha256').update(JSON.stringify(checkpoint)).digest('hex');
await putImmutable(`zeref/checkpoints/${String(state.tick).padStart(12,'0')}-${checkpointHash}.json`,checkpoint);
console.log('ZEREF_ETERNITY_MIRROR '+JSON.stringify({
  status:'PASSED',
  account,
  container,
  diary_identity:diaryIdentity,
  model_identity:modelIdentity,
  diary_events_seen:entries.length,
  verified_chain_tick:chain.tick,
  verified_head_hash:chain.head,
  created,
  already_present:alreadyPresent,
  existing_verified:existingVerified,
  writes:created,
  retries,
  concurrency:MIRROR_CONCURRENCY,
  deletes:0,
  mode:'append-only-create-only'
}));
