#!/usr/bin/env node
/**
 * Additive, append-only second-account mirror for the Zeref Eternity Loop.
 * Verifies the complete canonical diary before creating containers or writing blobs.
 * It never lists, overwrites, or deletes existing production objects.
 */
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {verifyChain} from '../lib/zeref/zeref-diary.mjs';
import {storageConfig,ensureContainer,putBlob,getBlob} from '../lib/cosmos/azure-blob.mjs';

const dir=process.argv[2];
if(!dir)throw new Error('Usage: zeref-eternity-mirror.mjs <diary-dir>');
const account='cosmosq95dn3zbxi';
const container=String(process.env.COSMOSQ95DN3ZBXI_STORAGE_CONTAINER||'beastbox-eternity').trim();
const cfg=storageConfig({
  AZURE_STORAGE_ACCOUNT_NAME:account,
  AZURE_STORAGE_ACCOUNT_KEY:process.env.COSMOSQ95DN3ZBXI_STORAGE_ACCOUNT_KEY||'',
  AZURE_STORAGE_SAS_TOKEN:process.env.COSMOSQ95DN3ZBXI_STORAGE_SAS_TOKEN||'',
  AZURE_STORAGE_CONTAINER_SAS_URL:process.env.COSMOSQ95DN3ZBXI_STORAGE_CONTAINER_SAS_URL||'',
  AZURE_STORAGE_CONTAINER:container,
  AZURE_STORAGE_BLOB_ENDPOINT:`https://${account}.blob.core.windows.net`
});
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
if(identity?.beast_id!=='bb-deada969')throw new Error('Canonical Zeref identity check failed.');
const chain=verifyChain(entries,identity);
if(!chain.ok)throw new Error('Diary chain invalid at tick '+chain.tick+': '+chain.reason);
if(!Number.isSafeInteger(state.tick)||state.tick!==chain.tick)throw new Error('state.json tick does not match the verified diary head.');
if((state.last_entry_hash??null)!==(chain.head??null))throw new Error('state.json hash does not match the verified diary head.');
for(const entry of entries){
  if(entry.beast_id!=='bb-deada969')throw new Error('Non-canonical diary identity found at tick '+entry.tick+'.');
  if(!Number.isSafeInteger(entry.tick)||typeof entry.hash!=='string'||!entry.hash)throw new Error('Invalid diary event at tick '+entry.tick+'.');
}

await ensureContainer(cfg);
let created=0,alreadyPresent=0,existingVerified=0;
async function putImmutable(name,value){
  const body=JSON.stringify(value)+'\n';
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
}
for(const entry of entries){
  const payload={schema:'beastbox-eternity-event/v1',identity:'bb-deada969',tick:entry.tick,hash:entry.hash,entry};
  const digest=createHash('sha256').update(JSON.stringify(payload)).digest('hex');
  await putImmutable(`zeref/events/${String(entry.tick).padStart(12,'0')}-${digest}.json`,payload);
}
const checkpoint={schema:'beastbox-eternity-checkpoint/v1',identity:'bb-deada969',tick:state.tick,head_hash:state.last_entry_hash||null,state};
const checkpointHash=createHash('sha256').update(JSON.stringify(checkpoint)).digest('hex');
await putImmutable(`zeref/checkpoints/${String(state.tick).padStart(12,'0')}-${checkpointHash}.json`,checkpoint);
console.log('ZEREF_ETERNITY_MIRROR '+JSON.stringify({
  status:'PASSED',
  account,
  container,
  identity:'bb-deada969',
  diary_events_seen:entries.length,
  verified_chain_tick:chain.tick,
  verified_head_hash:chain.head,
  created,
  already_present:alreadyPresent,
  existing_verified:existingVerified,
  writes:created,
  deletes:0,
  mode:'append-only-create-only'
}));
