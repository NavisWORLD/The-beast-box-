import test from 'node:test';
import assert from 'node:assert/strict';
import {storagePeerConfig,ensureContainer} from '../lib/cosmos/azure-blob.mjs';

const key=Buffer.alloc(32,23).toString('base64');
const accountKeyEnv={
 AZUREQUANTUMB0AB_STORAGE_ACCOUNT_KEY:key,
 AZUREQUANTUMB0AB_STORAGE_CONTAINER:'beastbox'
};

async function withFetch(fetcher,fn){
 const previous=globalThis.fetch;
 globalThis.fetch=fetcher;
 try{return await fn();}finally{globalThis.fetch=previous;}
}

test('account credential creates a missing pinned peer container',async()=>{
 const cfg=storagePeerConfig('azurequantumb0ab',accountKeyEnv);
 let request;
 await withFetch(async(url,options)=>{
  request={url:new URL(url),options};
  return new Response(null,{status:201});
 },async()=>{
  assert.equal(await ensureContainer(cfg),true);
 });
 assert.equal(request.options.method,'PUT');
 assert.equal(request.url.hostname,'azurequantumb0ab.blob.core.windows.net');
 assert.equal(request.url.pathname,'/beastbox');
 assert.equal(request.url.searchParams.get('restype'),'container');
});

test('idempotent create accepts only Azure ContainerAlreadyExists',async()=>{
 const cfg=storagePeerConfig('azurequantumb0ab',accountKeyEnv);
 await withFetch(async()=>new Response('<Code>ContainerAlreadyExists</Code>',{status:409}),async()=>{
  assert.equal(await ensureContainer(cfg),true);
 });
 await withFetch(async()=>new Response('<Code>AuthorizationFailure</Code>',{status:409}),async()=>{
  await assert.rejects(()=>ensureContainer(cfg),/AuthorizationFailure/);
 });
});

test('other Azure 409 conflicts are not mistaken for an existing container',async()=>{
 const cfg=storagePeerConfig('azurequantumb0ab',accountKeyEnv);
 for(const code of ['AccountBeingCreated','ContainerBeingDeleted','LeaseIdMissing']){
  await withFetch(async()=>new Response('<Code>'+code+'</Code>',{status:409}),async()=>{
   await assert.rejects(()=>ensureContainer(cfg),new RegExp(code));
  });
 }
});

test('container SAS checks the exact container and never attempts create',async()=>{
 const cfg=storagePeerConfig('azurequantumb0ab',{
  AZUREQUANTUMB0AB_STORAGE_CONTAINER_SAS_URL:'https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'
 });
 let method;
 await withFetch(async(_url,options)=>{
  method=options.method;
  return new Response('<Code>ContainerNotFound</Code>',{status:404,headers:{'x-ms-error-code':'ContainerNotFound'}});
 },async()=>{
  await assert.rejects(()=>ensureContainer(cfg),/ContainerNotFound/);
 });
 assert.equal(method,'HEAD');
});

test('container SAS accepts an existing container without mutation',async()=>{
 const cfg=storagePeerConfig('beastcosmos',{
  BEASTCOSMOS_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'
 });
 let method;
 await withFetch(async(_url,options)=>{
  method=options.method;
  return new Response(null,{status:200});
 },async()=>{
  assert.equal(await ensureContainer(cfg),true);
 });
 assert.equal(method,'HEAD');
});
