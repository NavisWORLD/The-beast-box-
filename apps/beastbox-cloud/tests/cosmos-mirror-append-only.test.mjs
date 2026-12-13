import test from 'node:test';
import assert from 'node:assert/strict';
import {storageConfig} from '../lib/cosmos/azure-blob.mjs';
import {mirrorZeref} from '../lib/cosmos/cosmos-store.mjs';
import {genesisState,stepDiary,verifyChain,summarize} from '../lib/zeref/zeref-diary.mjs';
import {ZEREF_PROFILE} from '../lib/zeref/zeref-mind.mjs';

function fakeBlobFetch(){
 const blobs=new Map();let serial=0;let puts=0;
 return {blobs,get puts(){return puts;},fetch:async(url,init={})=>{
  const u=new URL(url);const name=u.pathname.split('/').slice(2).join('/');
  const method=String(init.method||'GET').toUpperCase();
  const headers=Object.fromEntries(Object.entries(init.headers||{}).map(([k,v])=>[k.toLowerCase(),String(v)]));
  const old=blobs.get(name);
  if(method==='GET')return old?new Response(old.text,{status:200,headers:{etag:old.etag}}):new Response('',{status:404});
  if(method==='PUT'){
   if(headers['if-none-match']==='*'&&old)return new Response('',{status:412});
   if(headers['if-match']&&(!old||headers['if-match']!==old.etag))return new Response('',{status:412});
   const etag='"e'+(++serial)+'"';blobs.set(name,{text:String(init.body??''),etag});puts++;
   return new Response('',{status:201,headers:{etag}});
  }
  throw new Error('unexpected method '+method);
 }};
}

const profile={schema:'cosmos-beast-public/v1',id:ZEREF_PROFILE.id,name:ZEREF_PROFILE.name,
 provenance:{kind:'recorded-quantum-genome',backend:'ibm_marrakesh'}};
function snapshot(state,entries){
 return {profile,stateText:JSON.stringify(state)+'\n',logText:entries.map(e=>JSON.stringify(e)).join('\n')+'\n',
  latestText:JSON.stringify(summarize(state,entries))+'\n'};
}
function next(state,now){
 const result=stepDiary(state,{now,growth:{ok:false,error:'test fixture'}});
 return {state:result.state,entry:result.entry};
}

test('Zeref mirror creates once, is idempotent, and appends only verified diary suffixes',async()=>{
 const cfg=storageConfig({AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=x&sig=y',AZURE_STORAGE_CONTAINER:'beastbox'});
 assert.equal(cfg.account,'beastcosmos');
 const fake=fakeBlobFetch();const real=globalThis.fetch;globalThis.fetch=fake.fetch;
 try{
  const zero=genesisState();const one=next(zero,'2026-12-12T20:00:00.000Z');
  const first=snapshot(one.state,[one.entry]);
  await mirrorZeref(cfg,first);
  const initialPuts=fake.puts;
  await mirrorZeref(cfg,first);
  assert.equal(fake.puts,initialPuts,'replaying the same head must not rewrite blobs');
  const two=next(one.state,'2026-12-12T20:30:00.000Z');
  const extended=snapshot(two.state,[one.entry,two.entry]);
  await mirrorZeref(cfg,extended);
  const log=fake.blobs.get('beasts/'+ZEREF_PROFILE.id+'/diary.jsonl').text;
  const entries=log.split('\n').filter(Boolean).map(JSON.parse);
  const chain=verifyChain(entries,two.state.identity);
  assert.equal(chain.ok,true);
  assert.equal(chain.tick,2);
  assert.equal(chain.head,two.state.last_entry_hash);
  assert.equal(JSON.parse(fake.blobs.get('beasts/'+ZEREF_PROFILE.id+'/state.json').text).tick,2);
 }finally{globalThis.fetch=real;}
});

test('Zeref mirror refuses a divergent history without changing the stored diary',async()=>{
 const cfg=storageConfig({AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=x&sig=y',AZURE_STORAGE_CONTAINER:'beastbox'});
 const fake=fakeBlobFetch();const real=globalThis.fetch;globalThis.fetch=fake.fetch;
 try{
  const zero=genesisState();const one=next(zero,'2026-12-12T20:00:00.000Z');
  await mirrorZeref(cfg,snapshot(one.state,[one.entry]));
  const before=fake.blobs.get('beasts/'+ZEREF_PROFILE.id+'/diary.jsonl').text;
  const divergent=next(zero,'2026-12-12T20:05:00.000Z');
  await assert.rejects(()=>mirrorZeref(cfg,snapshot(divergent.state,[divergent.entry])),/does not extend/);
  assert.equal(fake.blobs.get('beasts/'+ZEREF_PROFILE.id+'/diary.jsonl').text,before);
 }finally{globalThis.fetch=real;}
});
