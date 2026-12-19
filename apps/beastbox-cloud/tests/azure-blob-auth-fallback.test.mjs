import test from 'node:test';
import assert from 'node:assert/strict';
import {storageConfig,storageConfigs,primaryStorageConfig,ensureContainer,getBlob,putBlob} from '../lib/cosmos/azure-blob.mjs';

const key=Buffer.alloc(32,23).toString('base64');
const accountSas='sv=2023-11-03&ss=b&srt=sco&sp=rlacwd&sig=redacted';
const containerSasUrl='https://azurequantumb0ab.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted';
const connectionString=`DefaultEndpointsProtocol=https;AccountName=azurequantumb0ab;AccountKey=${key};EndpointSuffix=core.windows.net`;
const base={AZURE_STORAGE_ACCOUNT_NAME:'azurequantumb0ab',AZURE_STORAGE_CONTAINER:'beastbox'};
const authFail=(status,code)=>new Response(`<?xml version="1.0"?><Error><Code>${code}</Code><Message>test only</Message></Error>`,{status,headers:{'x-ms-error-code':code}});

// Mocked fetch only. No real Azure calls, no secrets, no credential values.
function mockFetch(handler){
 const calls=[];
 const warnings=[];
 const previousFetch=globalThis.fetch;
 const previousWarn=console.warn;
 console.warn=(...args)=>{warnings.push(args.join(' '));};
 globalThis.fetch=async (url,options)=>{
  const headers=Object.fromEntries(Object.entries(options.headers||{}).map(([k,v])=>[k.toLowerCase(),String(v)]));
  calls.push({url:String(url),method:options.method,headers});
  return handler(String(url),options,headers,calls.length);
 };
 return {calls,warnings,restore(){globalThis.fetch=previousFetch;console.warn=previousWarn;}};
}

test('storageConfigs lists candidates in precedence order and storageConfig is the first',()=>{
 const env={...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas,AZURE_STORAGE_CONTAINER_SAS_URL:containerSasUrl};
 const list=storageConfigs(env);
 assert.equal(list.length,3);
 assert.deepEqual(list.map(c=>c.mode),['key','sas','sas']);
 assert.equal(list[0].account,'azurequantumb0ab');
 assert.equal(list[1].accountSas,true);
 assert.equal(list[2].container,'beastbox');
 assert.deepEqual(storageConfig(env),list[0]);
});

test('an invalid credential no longer silently skips a valid same-peer credential below it',()=>{
 // Valid key, then an unparseable connection string, then a valid account SAS.
 // Peer architecture: the invalid connection string is recorded loudly and
 // the valid SAS token below it is still tried. The old stop-the-walk
 // behavior silently skipped it.
 const env={...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_SAS_TOKEN:accountSas};
 assert.equal(storageConfigs(env).length,2);
 assert.equal(storageConfigs(env)[0].mode,'key');
 assert.equal(storageConfigs(env)[1].mode,'sas');
 assert.equal(storageConfigs(env)[1].account,'azurequantumb0ab');
 const pinned=primaryStorageConfig(env);
 assert.equal(pinned.mode,'key');
 assert.equal(pinned.fallbacks.length,1);
 assert.equal(pinned.fallbacks[0].account,'azurequantumb0ab');
 assert.equal(pinned.invalidCredentials.length,1);
 assert.equal(pinned.invalidCredentials[0].slot,'connectionString');
 assert.equal(pinned.invalidCredentials[0].errorCode,'CONNECTION_STRING_UNRECOGNIZED_SHAPE');
 // Invalid connection string plus a valid other-peer SAS URL: the URL is
 // still a candidate for its own peer, but the primary resolver refuses it.
 assert.equal(storageConfigs({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'}).length,1);
 assert.equal(storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'}).account,'beastcosmos');
 assert.throws(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string',AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'}),/pinned azurequantumb0ab\/beastbox/);
 // Invalid credential with nothing valid below it fails loudly, named.
 assert.throws(()=>primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:'not a connection string'}),/CONNECTION_STRING_UNRECOGNIZED_SHAPE/);
});

test('connection string validation matches the key branch',()=>{
 const badAccount=connectionString.replace('azurequantumb0ab','bad_name');
 assert.equal(storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:badAccount}),null);
 const shortKey=connectionString.replace(key,Buffer.alloc(16,1).toString('base64'));
 assert.equal(storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:shortKey}),null);
 const userinfo=connectionString.replace('DefaultEndpointsProtocol=https','DefaultEndpointsProtocol=https;BlobEndpoint=https://user:pass@azurequantumb0ab.blob.core.windows.net');
 assert.equal(storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:userinfo}),null);
 assert.equal(storageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:connectionString}).mode,'key');
});

test('primaryStorageConfig returns null with no credentials and throws on a non-pinned target',()=>{
 assert.equal(primaryStorageConfig({}),null);
 assert.equal(primaryStorageConfig({AZURE_STORAGE_CONTAINER:'beastbox'}),null);
 assert.throws(()=>primaryStorageConfig({AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'}),/pinned azurequantumb0ab\/beastbox/);
});

test('primaryStorageConfig attaches later pinned candidates as fallbacks and never another account',()=>{
 const env={...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas,AZURE_STORAGE_CONTAINER_SAS_URL:'https://beastcosmos.blob.core.windows.net/beastbox?sv=2023-11-03&sr=c&sp=rlwd&sig=redacted'};
 const cfg=primaryStorageConfig(env);
 assert.equal(cfg.mode,'key');
 assert.equal(cfg.account,'azurequantumb0ab');
 assert.equal(cfg.fallbacks.length,1);
 assert.equal(cfg.fallbacks[0].mode,'sas');
 assert.equal(cfg.fallbacks[0].account,'azurequantumb0ab');
});

test('a good key wins and no fallback call happens',async()=>{
 const mock=mockFetch((url,options)=>{
  if(options.method==='PUT')return new Response('',{status:201,headers:{etag:'"etag1"'}});
  return new Response('{"ok":true}',{status:200,headers:{etag:'"etag1"'}});
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  assert.equal(await putBlob(cfg,'cosmos/cursor.json','{}'),'"etag1"');
  assert.equal(mock.calls.length,1);
  const got=await getBlob(cfg,'cosmos/cursor.json');
  assert.equal(got.text,'{"ok":true}');
  assert.equal(mock.calls.length,2);
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});

test('a 403 on key falls back to the next working credential and succeeds',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(403,'AuthenticationFailed');
  if(options.method==='PUT')return new Response('',{status:201,headers:{etag:'"etag1"'}});
  return new Response('{"ok":true}',{status:200,headers:{etag:'"etag1"'}});
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  assert.equal(await putBlob(cfg,'cosmos/cursor.json','{}'),'"etag1"');
  assert.equal(mock.calls.length,2);
  assert.equal(mock.calls[0].headers.authorization.startsWith('SharedKey '),true);
  assert.equal(mock.calls[1].headers.authorization,undefined);
  assert.equal(mock.warnings.length,1);
  assert.match(mock.warnings[0],/from mode=key account=azurequantumb0ab container=beastbox status=403 to mode=sas account=azurequantumb0ab container=beastbox/);
  assert.ok(!mock.warnings[0].includes('sig=')&&!mock.warnings[0].includes('https://'));
  // The working credential is remembered: the next call goes straight to it.
  const got=await getBlob(cfg,'cosmos/cursor.json');
  assert.equal(got.text,'{"ok":true}');
  assert.equal(mock.calls.length,3);
  assert.equal(mock.calls[2].headers.authorization,undefined);
  assert.equal(mock.warnings.length,1);
 }finally{mock.restore();}
});

test('a 401 on connection string falls back to the SAS URL',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(401,'NoAuthenticationInformation');
  return new Response('{"ok":true}',{status:200,headers:{etag:'"etag1"'}});
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_CONNECTION_STRING:connectionString,AZURE_STORAGE_CONTAINER_SAS_URL:containerSasUrl});
  assert.equal(cfg.mode,'key');
  assert.equal(cfg.fallbacks.length,1);
  const got=await getBlob(cfg,'cosmos/cursor.json');
  assert.equal(got.text,'{"ok":true}');
  assert.equal(mock.calls.length,2);
  assert.equal(mock.warnings.length,1);
  assert.match(mock.warnings[0],/from mode=key account=azurequantumb0ab container=beastbox status=401 to mode=sas account=azurequantumb0ab container=beastbox/);
 }finally{mock.restore();}
});

test('all credentials failing auth throws the last auth error loudly',async()=>{
 const mock=mockFetch((url,options,headers)=>{
  if(headers.authorization)return authFail(403,'AuthenticationFailed');
  return authFail(401,'NoAuthenticationInformation');
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  let error=null;
  try{await putBlob(cfg,'cosmos/cursor.json','{}');}catch(e){error=e;}
  assert.ok(error);
  assert.equal(error.status,401);
  assert.equal(error.code,'NoAuthenticationInformation');
  assert.match(error.message,/HTTP 401 NoAuthenticationInformation/);
  assert.equal(mock.calls.length,2);
  assert.equal(mock.warnings.length,1);
 }finally{mock.restore();}
});

test('a 404 does NOT trigger fallback',async()=>{
 const mock=mockFetch(()=>new Response('',{status:404}));
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  assert.equal(await getBlob(cfg,'cosmos/cursor.json'),null);
  assert.equal(mock.calls.length,1);
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});

test('an unrelated 409 on ensureContainer rejects and does NOT trigger fallback',async()=>{
 const mock=mockFetch(()=>authFail(409,'LeaseIdMissing'));
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  await assert.rejects(()=>ensureContainer(cfg),error=>{
   assert.equal(error.status,409);
   assert.equal(error.code,'LeaseIdMissing');
   return true;
  });
  assert.equal(mock.calls.length,1);
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});

test('ContainerAlreadyExists is an idempotent create race, not a fallback trigger',async()=>{
 const mock=mockFetch(()=>authFail(409,'ContainerAlreadyExists'));
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  assert.equal(await ensureContainer(cfg),true);
  assert.equal(mock.calls.length,1);
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});

test('ensureContainer uses a same-peer account SAS when a container SAS is the first candidate',async()=>{
 const mock=mockFetch(()=>new Response('',{status:201}));
 try{
  const containerSas='sv=2023-11-03&sr=c&sp=rlwd&sig=container-only';
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_CONTAINER_SAS_TOKEN:containerSas,AZURE_STORAGE_SAS_TOKEN:accountSas});
  assert.equal(cfg.mode,'sas');
  assert.equal(cfg.accountSas,false);
  assert.equal(await ensureContainer(cfg),true);
  assert.equal(mock.calls.length,1);
  assert.match(mock.calls[0].url,/ss=b/);
  assert.doesNotMatch(mock.calls[0].url,/sr=c/);
 }finally{mock.restore();}
});

test('container-scoped SAS alone verifies that the exact container exists',async()=>{
 const mock=mockFetch((url,options)=>{
  assert.equal(options.method,'HEAD');
  assert.match(url,/azurequantumb0ab\.blob\.core\.windows\.net\/beastbox\?restype=container&/);
  return new Response('',{status:200});
 });
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_CONTAINER_SAS_TOKEN:'sv=2023-11-03&sr=c&sp=rlwd&sig=container-only'});
  assert.equal(await ensureContainer(cfg),true);
  assert.equal(mock.calls.length,1);
  assert.equal(mock.calls[0].method,'HEAD');
 }finally{mock.restore();}
});

test('container-scoped SAS reports a missing container before any blob write',async()=>{
 const mock=mockFetch(()=>new Response('<Code>ContainerNotFound</Code>',{status:404,headers:{'x-ms-error-code':'ContainerNotFound'}}));
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_CONTAINER_SAS_TOKEN:'sv=2023-11-03&sr=c&sp=rlwd&sig=container-only'});
  await assert.rejects(()=>ensureContainer(cfg),error=>{
   assert.equal(error.status,404);
   assert.equal(error.code,'CONTAINER_NOT_FOUND_NO_CREATE_CREDENTIAL');
   assert.match(error.message,/no same-peer account-level create credential/);
   return true;
  });
  assert.equal(mock.calls.length,1);
  assert.equal(mock.calls[0].method,'HEAD');
 }finally{mock.restore();}
});

test('a network error does NOT trigger fallback',async()=>{
 const mock=mockFetch(()=>{throw new Error('socket hang up');});
 try{
  const cfg=primaryStorageConfig({...base,AZURE_STORAGE_ACCOUNT_KEY:key,AZURE_STORAGE_SAS_TOKEN:accountSas});
  await assert.rejects(()=>getBlob(cfg,'cosmos/cursor.json'),/socket hang up/);
  assert.equal(mock.calls.length,1);
  assert.equal(mock.warnings.length,0);
 }finally{mock.restore();}
});
